import secrets
import uuid
from datetime import timedelta
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone


def identifier():
    return uuid.uuid4().hex


def invite_code():
    return secrets.token_hex(16).upper()


def invite_expiry():
    return timezone.now() + timedelta(days=30)


class User(AbstractUser):
    id = models.CharField(primary_key=True, max_length=40, default=identifier, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=[('teacher', 'Teacher'), ('student', 'Student')])
    is_demo = models.BooleanField(default=False)


class Subject(models.Model):
    id = models.SlugField(primary_key=True)
    name = models.CharField(max_length=80)
    symbol = models.CharField(max_length=8)


class Classroom(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    name = models.CharField(max_length=80)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    teacher = models.ForeignKey(User, on_delete=models.PROTECT)
    invite_code = models.CharField(max_length=32, default=invite_code, unique=True)
    invite_expires_at = models.DateTimeField(default=invite_expiry)
    students = models.ManyToManyField(User, through='Membership', related_name='classrooms')


class Membership(models.Model):
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE)
    student = models.ForeignKey(User, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['classroom', 'student'], name='one_membership')]


class Test(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    topic = models.CharField(max_length=150)
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT,
                              related_name='authored_tests')
    description = models.TextField(blank=True, default='')


class Attachment(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name='attachments')
    storage_name = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=200)
    mime = models.CharField(max_length=80)
    kind = models.CharField(max_length=10)
    size = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at', 'id']


class RateLimit(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    window_start = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)


class PasswordResetDelivery(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    email = models.EmailField()
    created_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=['processed_at', 'next_attempt_at'], name='reset_delivery_pending')]


class Question(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name='questions')
    title = models.CharField(max_length=500)
    order = models.PositiveIntegerField()
    options = models.JSONField(default=list)
    correct_option = models.CharField(max_length=2)

    class Meta:
        ordering = ['order']
        constraints = [models.UniqueConstraint(fields=['test', 'order'], name='question_order')]


class Assignment(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    test = models.ForeignKey(Test, on_delete=models.PROTECT)
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE)
    student = models.ForeignKey(User, on_delete=models.CASCADE)
    assigned_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['test', 'classroom', 'student'], name='one_assignment')]


class Attempt(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=identifier)
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='attempts')
    status = models.CharField(max_length=12, default='in_progress')
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ['started_at', 'id']
        constraints = [models.UniqueConstraint(fields=['assignment'], condition=Q(status='in_progress'), name='one_open_attempt')]


class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.PROTECT)
    value = models.CharField(max_length=2, blank=True)
    is_correct = models.BooleanField(default=False)
    legacy = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt', 'question'], name='one_answer')]
