import json
from datetime import timedelta
from functools import wraps
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError, RequestDataTooBig
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.cache import never_cache
from .models import (User, Subject, Classroom, Membership, Test, Assignment, Attempt, Answer,
                     RateLimit, PasswordResetDelivery, invite_code, invite_expiry)
from .services import dataset_for, user_json, teacher_test_filter
from .security import allow_request, rate_key


class ApiError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def api(method, public=False):
    def decorate(fn):
        @never_cache
        @wraps(fn)
        def wrapped(request, *args, **kwargs):
            try:
                if request.method != method:
                    raise ApiError('Метод не поддерживается.', 405)
                if not public and not request.user.is_authenticated:
                    raise ApiError('Войдите в аккаунт.', 401)
                if method=='POST':
                    if request.content_type != 'application/json':
                        raise ApiError('Ожидается JSON.', 415)
                    try:
                        request.payload = json.loads(request.body)
                    except (ValueError, UnicodeDecodeError):
                        raise ApiError('Некорректный JSON.')
                    if not isinstance(request.payload, dict):
                        raise ApiError('Ожидается объект JSON.')
                return JsonResponse(fn(request, *args, **kwargs))
            except ApiError as error:
                return JsonResponse({'error':error.message}, status=error.status)
            except RequestDataTooBig:
                return JsonResponse({'error':'Слишком большой запрос.'}, status=413)
            except ValidationError as error:
                return JsonResponse({'error':' '.join(error.messages)}, status=400)
            except IntegrityError:
                return JsonResponse({'error':'Запись уже существует или была изменена. Обновите страницу.'}, status=409)
        return wrapped
    return decorate


def csrf_failure(request, reason=''):
    return JsonResponse({'error':'Сессия формы устарела. Обновите страницу и повторите действие.'}, status=403)


def text(data, key, maximum=150):
    value = data.get(key, '')
    if not isinstance(value, str) or not value.strip() or len(value)>maximum:
        raise ApiError(f'Заполните поле «{key}» (до {maximum} символов).')
    return value.strip()


def teacher(request):
    if request.user.role != 'teacher':
        raise ApiError('Это действие доступно преподавателю.', 403)


def find(query):
    item = query.first()
    if item is None:
        raise ApiError('Запись не найдена или недоступна.', 404)
    return item


def throttle(request, purpose, limit=40, seconds=900, identity=None):
    identity = identity if identity is not None else getattr(request, 'client_ip', request.META.get('REMOTE_ADDR', 'local'))
    if not allow_request(purpose, identity, limit, seconds):
        raise ApiError('Слишком много попыток. Попробуйте позже.', 429)


def password_text(data):
    # Spaces are meaningful password characters; never silently normalize them.
    value = data.get('password', '')
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ApiError('Введите пароль длиной до 256 символов.')
    return value


def invited_class(data):
    code = text(data, 'invite_code', 32).upper()
    classes = Classroom.objects.filter(invite_code=code, invite_expires_at__gt=timezone.now(), teacher__is_active=True)
    if not settings.DEMO_MODE:
        classes = classes.filter(teacher__is_demo=False)
    return find(classes)


@api('GET', public=True)
def bootstrap(request):
    demo = []
    if settings.DEMO_MODE:
        demo = [user_json(u) for u in User.objects.filter(is_demo=True).order_by('id')]
    return {'user':user_json(request.user) if request.user.is_authenticated else None,
            'csrf':get_token(request), 'demo_profiles':demo,
            'password_reset_available':settings.PASSWORD_RESET_AVAILABLE, 'dataset':dataset_for(request.user)}


@api('POST', public=True)
def sign_in(request):
    throttle(request, 'login', limit=200)
    email = text(request.payload, 'email', 150).lower()
    throttle(request, 'login-account', limit=10, identity=email)
    password = password_text(request.payload)
    user = authenticate(request, username=email, password=password)
    if not user or (user.is_demo and not settings.DEMO_MODE):
        raise ApiError('Неверный email или пароль.', 401)
    RateLimit.objects.filter(pk=rate_key('login-account', email)).delete()
    login(request, user)
    return {'ok':True}


@api('POST', public=True)
def register(request):
    throttle(request, 'register')
    data = request.payload
    email = text(data, 'email', 150).lower()
    validate_email(email)
    role = text(data, 'role')
    if role not in ['student', 'teacher']:
        raise ApiError('Выберите роль ученика или преподавателя.')
    if User.objects.filter(email=email).exists():
        raise ApiError('Аккаунт с таким email уже существует.')
    user = User(username=email, email=email, role=role,
                first_name=text(data, 'first_name', 60), last_name=text(data, 'last_name', 60))
    password = password_text(data)
    validate_password(password, user)
    classroom = invited_class(data) if role == 'student' and data.get('invite_code') else None
    with transaction.atomic():
        if User.objects.count() >= settings.MAX_USERS:
            raise ApiError('Регистрация временно закрыта: достигнут лимит аккаунтов сервера. Обратитесь к владельцу.', 409)
        user.set_password(password)
        user.save()
        if classroom:
            Membership.objects.create(classroom=classroom, student=user)
    login(request, user)
    return {'ok':True}


@api('POST')
def sign_out(request):
    logout(request)
    return {'ok':True}


@api('POST')
def create_class(request):
    teacher(request)
    subject = find(Subject.objects.filter(id=text(request.payload, 'subject_id')))
    name = text(request.payload, 'name', 50)
    classroom = Classroom.objects.create(teacher=request.user, subject=subject, name=f'{name} · {subject.name}')
    return {'id':classroom.id, 'invite_code':classroom.invite_code,
            'invite_expires_at':classroom.invite_expires_at.isoformat()}


@api('POST')
def join_class(request):
    if request.user.role != 'student':
        raise ApiError('Присоединение доступно ученику.', 403)
    throttle(request, 'join')
    classroom = invited_class(request.payload)
    Membership.objects.get_or_create(classroom=classroom, student=request.user)
    return {'id':classroom.id}


@api('POST')
@transaction.atomic
def assign_work(request):
    teacher(request)
    classroom = find(Classroom.objects.filter(id=text(request.payload, 'class_id'), teacher=request.user))
    test = find(Test.objects.select_for_update().filter(teacher_test_filter(request.user),
                id=text(request.payload, 'test_id'), subject=classroom.subject))
    students = classroom.students.all()
    if request.payload.get('student_id'):
        students = students.filter(id=text(request.payload, 'student_id'))
    if not students.exists():
        raise ApiError('В выбранном классе пока нет этих учеников.')
    created = 0
    for student in students:
        _, added = Assignment.objects.get_or_create(test=test, classroom=classroom, student=student)
        created += added
    return {'created':created}


@api('POST')
@transaction.atomic
def start_work(request, assignment_id):
    assignment = find(Assignment.objects.filter(id=assignment_id, student=request.user))
    attempt, _ = Attempt.objects.get_or_create(assignment=assignment, status='in_progress')
    return {'id':attempt.id}


def record_answers(request, attempt_id, submit):
    attempt = find(Attempt.objects.select_for_update().filter(id=attempt_id, assignment__student=request.user))
    if attempt.status == 'completed':
        if submit:
            return {'ok':True, 'already_submitted':True}
        raise ApiError('Эта попытка уже отправлена.', 409)
    answers = request.payload.get('answers')
    if not isinstance(answers, dict):
        raise ApiError('Ожидается список ответов.')
    questions = {q.id:q for q in attempt.assignment.test.questions.all()}
    if any(key not in questions for key in answers):
        raise ApiError('Ответ относится к другой работе.')
    for key, value in answers.items():
        if not isinstance(value, str) or value not in [o['id'] for o in questions[key].options]:
            raise ApiError('Выберите предложенный вариант ответа.')
    if submit and set(answers) != set(questions):
        raise ApiError('Ответьте на все задания перед отправкой.')
    for key, value in answers.items():
        Answer.objects.update_or_create(attempt=attempt, question_id=key, defaults={
            'value':value, 'is_correct':submit and value==questions[key].correct_option, 'legacy':False})
    if submit:
        attempt.status = 'completed'
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=['status', 'finished_at'])
    return {'ok':True}


@api('POST')
@transaction.atomic
def save_work(request, attempt_id):
    return record_answers(request, attempt_id, False)


@api('POST')
@transaction.atomic
def submit_work(request, attempt_id):
    return record_answers(request, attempt_id, True)


@api('POST')
def rotate_invite(request, class_id):
    teacher(request)
    classroom = find(Classroom.objects.filter(id=class_id, teacher=request.user))
    classroom.invite_code = invite_code()
    classroom.invite_expires_at = invite_expiry()
    classroom.save(update_fields=['invite_code', 'invite_expires_at'])
    return {'invite_code':classroom.invite_code,
            'invite_expires_at':classroom.invite_expires_at.isoformat()}


@api('POST', public=True)
def password_reset(request):
    if not settings.PASSWORD_RESET_AVAILABLE:
        raise ApiError('Восстановление пароля не настроено. Обратитесь к владельцу сервера.', 503)
    throttle(request, 'password-reset', limit=10, seconds=3600)
    email = text(request.payload, 'email', 150).lower()
    validate_email(email)
    allowed = allow_request('password-reset-email', email, limit=3, seconds=3600)
    # Queue the same payload for existing and unknown accounts; SMTP runs off-request.
    if allowed:
        with transaction.atomic():
            if PasswordResetDelivery.objects.filter(processed_at__isnull=True).count() < 1000:
                PasswordResetDelivery.objects.create(email=email)
    return {'ok':True, 'message':'Если аккаунт существует, письмо с инструкцией будет отправлено на указанный email.'}


@api('POST', public=True)
def password_reset_confirm(request):
    throttle(request, 'password-reset-confirm', limit=30)
    try:
        uid = force_str(urlsafe_base64_decode(text(request.payload, 'uid', 100)))
    except (ValueError, UnicodeDecodeError, OverflowError):
        raise ApiError('Ссылка недействительна или устарела.')
    token = text(request.payload, 'token', 150)
    with transaction.atomic():
        users = User.objects.select_for_update().filter(pk=uid, is_active=True)
        if not settings.DEMO_MODE:
            users = users.filter(is_demo=False)
        user = users.first()
        if user is None or not default_token_generator.check_token(user, token):
            raise ApiError('Ссылка недействительна или устарела.')
        password = password_text(request.payload)
        validate_password(password, user)
        user.set_password(password)
        user.save(update_fields=['password'])
    # Django session authentication hashes invalidate all earlier logged-in sessions.
    logout(request)
    return {'ok':True}
