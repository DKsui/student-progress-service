"""Отбор разрешённых данных и адаптер существующего Python-расчёта к ORM."""
from collections import defaultdict
from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from student_progress.report import build_report
from .models import User, Subject, Classroom, Membership, Test, Question, Assignment, Attempt, Answer


def user_json(user):
    return {'id': user.id, 'role': user.role, 'first_name': user.first_name,
            'last_name': user.last_name, 'email': user.email, 'is_demo': user.is_demo}


def task_json(question):
    # Ключи правильных ответов никогда не отправляются в браузер.
    return {'id': question.id, 'title': question.title, 'order': question.order,
            'options': question.options, 'correct': None, 'answer': ''}


def teacher_test_filter(user):
    visible = Q(owner=user)
    if settings.DEMO_MODE:
        visible |= Q(owner__isnull=True)
    return visible


def attachment_json(attachment):
    return {'id': attachment.id, 'name': attachment.name, 'mime': attachment.mime,
            'size': attachment.size, 'kind': attachment.kind,
            'url': f'/api/attachments/{attachment.id}'}


def dataset_for(user):
    subjects = list(Subject.objects.values('id', 'name', 'symbol'))
    empty = {'meta': {'generated_at': timezone.now().date().isoformat(), 'synthetic': False, 'seed': 20261231, 'counts': {}},
             'users': [], 'classes': [], 'memberships': [], 'reports': [], 'catalog': [], 'subjects': subjects}
    if not user.is_authenticated:
        return empty
    classes = list((Classroom.objects.filter(teacher=user) if user.role=='teacher'
                    else Classroom.objects.filter(students=user)).select_related('subject').order_by('name'))
    members = Membership.objects.filter(classroom__in=classes)
    if user.role == 'student':
        members = members.filter(student=user)
    members = list(members.select_related('student'))
    users = {m.student_id: user_json(m.student) for m in members}
    users[user.id] = user_json(user)
    assignments = list(Assignment.objects.filter(classroom__in=classes, student_id__in=users).select_related('test').order_by('assigned_at', 'id'))
    assigned_test_ids = {a.test_id for a in assignments}
    if user.role == 'teacher':
        test_query = Test.objects.filter(teacher_test_filter(user) | Q(id__in=assigned_test_ids))
    else:
        test_query = Test.objects.filter(id__in=assigned_test_ids)
    tests = list(test_query.select_related('subject').prefetch_related('questions', 'attachments'))
    question_map = {q.id:q for t in tests for q in t.questions.all()}
    attempts = list(Attempt.objects.filter(assignment__in=assignments).prefetch_related('answers'))
    attempts_by_assignment = defaultdict(list)
    results_by_attempt = {}
    answer_maps = {}
    for attempt in attempts:
        attempts_by_assignment[attempt.assignment_id].append({'id':attempt.id, 'assignment_id':attempt.assignment_id, 'status':attempt.status, 'started_at':attempt.started_at.isoformat(), 'finished_at':attempt.finished_at.isoformat() if attempt.finished_at else ''})
        answers = list(attempt.answers.all())
        answer_maps[attempt.id] = {a.question_id:a for a in answers}
        results_by_attempt[attempt.id] = [{'id':str(a.pk), 'task_id':a.question_id, 'is_correct':str(int(a.is_correct))} for a in answers]
    assignments_by_user = defaultdict(list)
    for a in assignments:
        assignments_by_user[a.student_id].append({'id':a.id, 'test_id':a.test_id, 'class_id':a.classroom_id, 'user_id':a.student_id, 'assigned_at':a.assigned_at.isoformat()})
    memberships = [{'class_id':m.classroom_id, 'user_id':m.student_id} for m in members]
    memberships_by_class = defaultdict(list)
    for m in memberships:
        memberships_by_class[m['class_id']].append(m)
    adapter = {
        'users_by_id': users, 'classes_by_id': {c.id:{'id':c.id} for c in classes},
        'tests_by_id': {t.id:{'id':t.id, 'title':t.title} for t in tests},
        'tasks_by_id': {qid:{'id':qid} for qid in question_map},
        'test_tasks_by_test': {t.id:[{'task_id':q.id} for q in t.questions.all()] for t in tests},
        'memberships_by_class':memberships_by_class, 'assignments_by_user':assignments_by_user,
        'attempts_by_assignment':attempts_by_assignment, 'task_results_by_attempt':results_by_attempt,
    }
    tests_by_id = {t.id:t for t in tests}
    assignment_map = {a.id:a for a in assignments}
    reports = []
    for member in members:
        report = build_report(adapter, member.student_id, member.classroom_id)
        for work in report['tests']:
            test = tests_by_id[work['test_id']]
            selected = answer_maps.get(work['attempt_id'], {})
            work.update(topic=test.topic, subject_id=test.subject_id, description=test.description,
                        attachments=[attachment_json(a) for a in test.attachments.all()],
                        editable=False,
                        assigned_at=assignment_map[work['assignment_id']].assigned_at.isoformat())
            work['tasks'] = []
            for q in test.questions.all():
                answer = selected.get(q.id)
                work['tasks'].append({**task_json(q), 'answer':answer.value if answer else '',
                    'correct':answer.is_correct if answer and work['status']=='completed' else None})
            work['attempts'] = []
            work['active_attempt'] = None
            for attempt in attempts_by_assignment.get(work['assignment_id'], []):
                answers = answer_maps[attempt['id']]
                complete = attempt['status']=='completed'
                record = {**attempt, 'total':work['tasks_total'], 'answered':len(answers),
                    'correct':sum(a.is_correct for a in answers.values()) if complete else 0,
                    'answers':[{'task_id':a.question_id, 'value':a.value, 'correct':a.is_correct if complete else None, 'legacy':a.legacy} for a in answers.values()]}
                work['attempts'].append(record)
                if not complete:
                    work['active_attempt'] = record
        reports.append(report)
    catalog = []
    if user.role == 'teacher':
        assigned_catalog_ids = set(Assignment.objects.filter(test__in=tests).values_list('test_id', flat=True))
        catalog = [{'test_id':t.id, 'title':t.title, 'topic':t.topic, 'subject_id':t.subject_id,
                    'description':t.description, 'attachments':[attachment_json(a) for a in t.attachments.all()],
                    'editable':t.owner_id == user.id and t.id not in assigned_catalog_ids,
                    'tasks_total':len(t.questions.all()), 'tasks':[task_json(q) for q in t.questions.all()]}
                   for t in tests if t.owner_id == user.id or (settings.DEMO_MODE and t.owner_id is None)]
    return {**empty, 'users':list(users.values()), 'memberships':memberships, 'reports':reports, 'catalog':catalog,
            'classes':[{'id':c.id, 'name':c.name, 'teacher_id':c.teacher_id, 'subject_id':c.subject_id,
                        **({'invite_code':c.invite_code, 'invite_expires_at':c.invite_expires_at.isoformat()}
                           if user.role=='teacher' else {})} for c in classes]}
