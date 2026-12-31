import json
import random
import runpy
from pathlib import Path
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_datetime
from school.catalog import SUBJECTS, BANK, MATH_OPTIONS
from school.models import User, Subject, Classroom, Membership, Test, Question, Assignment, Attempt, Answer

DEMO_PASSWORD = 'KonturDemo2026!'


class Command(BaseCommand):
    help = 'Явно добавить учебный банк и вымышленные профили. Требуется KONTUR_DEMO=1 вне production.'

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEMO_MODE or getattr(settings, 'PRODUCTION', False) or __import__('os').environ.get('KONTUR_ENV') == 'production':
            raise CommandError('Демо отключено. Для отдельной учебной базы используйте npm run dev -- --demo.')
        app = Path(__file__).resolve().parents[4]
        source = runpy.run_path(str(app / 'scripts/generate_data.py'))
        rng = random.Random(20261231)
        for sid, name, symbol in SUBJECTS:
            Subject.objects.get_or_create(id=sid, defaults={'name': name, 'symbol': symbol})
        for topic, title in enumerate(source['TOPICS']):
            for variant in range(3):
                tid = f't-{topic*3+variant+1:02}'
                test, created = Test.objects.get_or_create(id=tid, defaults={'subject_id':'math', 'title':f'{title} · вариант {variant+1}', 'topic':title})
                if created:
                    for position in range(6):
                        index = (position+variant*2)%6
                        self.question(test, f'q-{topic*18+variant*6+position+1:03}', position, source['QUESTIONS'][topic][index], MATH_OPTIONS[topic][index], rng)
        for sid, topics in BANK.items():
            for topic, (title, questions) in enumerate(topics):
                for variant in range(4):
                    tid = f'{sid}-{topic}-{variant}'
                    test, created = Test.objects.get_or_create(id=tid, defaults={'subject_id':sid, 'title':f'{title} · вариант {variant+1}', 'topic':title})
                    if created:
                        for position in range(6):
                            question, choices = questions[(position+variant)%6]
                            self.question(test, f'{tid}-q{position}', position, question, choices, rng)
        if User.objects.filter(is_demo=True).exists():
            self.stdout.write('Банк готов; существующие профили сохранены.')
            return
        data = json.loads((app / 'src/generated/demo.json').read_text())
        # Один хеш для известных публичных учебных паролей; реальные регистрации имеют собственную соль.
        password = make_password(DEMO_PASSWORD)
        User.objects.bulk_create([User(id=u['id'], username=f"{u['id']}@demo.kontur.local", email=f"{u['id']}@demo.kontur.local", password=password, role=u['role'], first_name=u['first_name'], last_name=u['last_name'], is_demo=True) for u in data['users']])
        for i, classroom in enumerate(data['classes']):
            sid, name, _ = SUBJECTS[i//2]
            Classroom.objects.create(id=classroom['id'], name=classroom['name'].split(' · ')[0]+' · '+name, subject_id=sid, teacher_id=classroom['teacher_id'])
        Membership.objects.bulk_create([Membership(classroom_id=m['class_id'], student_id=m['user_id']) for m in data['memberships']])
        for report in data['reports']:
            classroom = Classroom.objects.get(pk=report['user']['class_id'])
            for index, work in enumerate(report['tests']):
                tid = work['test_id'] if classroom.subject_id == 'math' else f'{classroom.subject_id}-{index//4}-{index%4}'
                assignment = Assignment.objects.create(id=work['assignment_id'], test_id=tid, classroom=classroom, student_id=report['user']['user_id'], assigned_at=parse_datetime(work['assigned_at']))
                questions = list(Question.objects.filter(test_id=tid))
                for old in work['attempts']:
                    attempt = Attempt.objects.create(id=old['id'], assignment=assignment, status=old['status'], started_at=parse_datetime(old['started_at']), finished_at=parse_datetime(old['finished_at']) if old['finished_at'] else None)
                    # Исторические CSV содержат только отметки; новые ответы сохраняются полностью.
                    if old['id'] == work['attempt_id']:
                        flags = [t['correct'] for t in work['tasks'] if t['correct'] is not None]
                    else:
                        flags = [True]*old['correct'] + [False]*(old['answered']-old['correct'])
                    Answer.objects.bulk_create([Answer(attempt=attempt, question=q, is_correct=correct, legacy=True) for q, correct in zip(questions, flags)])
        self.stdout.write(f'Созданы {User.objects.count()} профилей и {Test.objects.count()} работ по 5 предметам.')

    def question(self, test, qid, position, title, choices, rng):
        correct = choices[0]
        choices = list(choices)
        rng.shuffle(choices)
        options = [{'id':chr(65+i), 'text':text} for i, text in enumerate(choices)]
        Question.objects.create(id=qid, test=test, order=position+1, title=title, options=options, correct_option=next(o['id'] for o in options if o['text']==correct))
