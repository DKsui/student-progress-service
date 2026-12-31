"""Teacher-owned work authoring. Assigned versions are immutable."""
from django.db import transaction
from .models import Assignment, Question, Subject, Test
from .services import attachment_json
from .views import ApiError, api, find, teacher, text

MAX_QUESTIONS = 40
MAX_TESTS_PER_TEACHER = 200


def optional_text(data, key, maximum):
    value = data.get(key, '')
    if not isinstance(value, str) or len(value) > maximum:
        raise ApiError(f'Поле «{key}» должно содержать не более {maximum} символов.')
    return value.strip()


def work_payload(data):
    result = {'title': text(data, 'title', 200), 'topic': text(data, 'topic', 150),
              'subject': find(Subject.objects.filter(id=text(data, 'subject_id'))),
              'description': optional_text(data, 'description', 20000)}
    questions = data.get('questions')
    if not isinstance(questions, list) or not 1 <= len(questions) <= MAX_QUESTIONS:
        raise ApiError(f'Добавьте от 1 до {MAX_QUESTIONS} заданий.')
    checked = []
    for position, question in enumerate(questions, start=1):
        if not isinstance(question, dict):
            raise ApiError('Некорректное задание.')
        title = text(question, 'title', 500)
        options = question.get('options')
        if not isinstance(options, list) or not 2 <= len(options) <= 6:
            raise ApiError('У каждого задания должно быть от 2 до 6 вариантов ответа.')
        values, ids = [], set()
        for option in options:
            if not isinstance(option, dict):
                raise ApiError('Некорректный вариант ответа.')
            option_id = text(option, 'id', 2)
            if not option_id.isascii() or not option_id.isalnum() or option_id in ids:
                raise ApiError('Идентификаторы вариантов должны быть уникальными буквами или цифрами.')
            ids.add(option_id)
            values.append({'id': option_id, 'text': text(option, 'text', 1000)})
        correct = question.get('correct_option')
        if not isinstance(correct, str) or correct not in ids:
            raise ApiError('Выберите один правильный ответ в каждом задании.')
        checked.append({'title': title, 'order': position, 'options': values, 'correct_option': correct})
    return result, checked


def own_work(request, test_id, *, mutable=False):
    teacher(request)
    query = Test.objects.select_for_update() if mutable else Test.objects.all()
    test = find(query.filter(id=test_id, owner=request.user))
    if mutable and Assignment.objects.filter(test=test).exists():
        raise ApiError('Работа уже назначена. Для изменений создайте новую работу.', 409)
    return test


@api('POST')
@transaction.atomic
def create_test(request):
    teacher(request)
    if Test.objects.filter(owner=request.user).count() >= MAX_TESTS_PER_TEACHER:
        raise ApiError('Достигнут лимит: 200 работ. Удалите ненужные неназначенные работы.', 409)
    data, questions = work_payload(request.payload)
    test = Test.objects.create(owner=request.user, **data)
    Question.objects.bulk_create([Question(test=test, **q) for q in questions])
    return {'id': test.id}


@api('GET')
def edit_detail(request, test_id):
    test = own_work(request, test_id)
    if Assignment.objects.filter(test=test).exists():
        raise ApiError('Назначенная работа доступна только для просмотра.', 409)
    return {'id': test.id, 'title': test.title, 'topic': test.topic,
            'subject_id': test.subject_id, 'description': test.description,
            'questions': [{'title': q.title, 'options': q.options,
                           'correct_option': q.correct_option} for q in test.questions.all()],
            'attachments': [attachment_json(a) for a in test.attachments.all()]}


@api('POST')
@transaction.atomic
def update_test(request, test_id):
    test = own_work(request, test_id, mutable=True)
    data, questions = work_payload(request.payload)
    for field, value in data.items():
        setattr(test, field, value)
    test.save(update_fields=list(data))
    test.questions.all().delete()
    Question.objects.bulk_create([Question(test=test, **q) for q in questions])
    return {'id': test.id}


def edit_test(request, test_id):
    return edit_detail(request, test_id) if request.method == 'GET' else update_test(request, test_id)


@api('POST')
@transaction.atomic
def delete_test(request, test_id):
    from .uploads import remove_stored_file
    test = own_work(request, test_id, mutable=True)
    paths = list(test.attachments.values_list('storage_name', flat=True))
    test.delete()
    for path in paths:
        transaction.on_commit(lambda path=path: remove_stored_file(path))
    return {'ok': True}
