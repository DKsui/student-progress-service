import io
import base64
import importlib
import json
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from django.apps import apps
from django.test import Client, TestCase, override_settings
from django.urls import path
from PIL import Image
from . import content, uploads, views
from .models import Assignment, Attachment, Classroom, Membership, Question, Subject, Test, User

urlpatterns = [
    path('api/bootstrap', views.bootstrap),
    path('api/tests', content.create_test),
    path('api/tests/<str:test_id>/edit', content.edit_test),
    path('api/tests/<str:test_id>/delete', content.delete_test),
    path('api/tests/<str:test_id>/attachments', uploads.upload_attachment),
    path('api/attachments/<str:attachment_id>', uploads.download_attachment),
    path('api/attachments/<str:attachment_id>/delete', uploads.delete_attachment),
    path('api/assign', views.assign_work),
]


@override_settings(ROOT_URLCONF=__name__, DEMO_MODE=False,
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ContentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user(username='owner@example.test', email='owner@example.test', role='teacher')
        cls.other = User.objects.create_user(username='other@example.test', email='other@example.test', role='teacher')
        cls.student = User.objects.create_user(username='student@example.test', email='student@example.test', role='student')
        cls.outsider = User.objects.create_user(username='outsider@example.test', email='outsider@example.test', role='student')
        cls.subject = Subject.objects.create(id='math', name='Математика', symbol='∑')
        cls.classroom = Classroom.objects.create(name='Класс', subject=cls.subject, teacher=cls.teacher)
        Membership.objects.create(classroom=cls.classroom, student=cls.student)
        cls.work = Test.objects.create(owner=cls.teacher, subject=cls.subject, title='Доли', topic='Дроби', description='Прочитайте условие.')
        cls.question = Question.objects.create(test=cls.work, title='Половина от 8?', order=1,
            options=[{'id': 'a', 'text': '4'}, {'id': 'b', 'text': '3'}], correct_option='a')

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        setting = override_settings(MEDIA_ROOT=self.directory.name)
        setting.enable()
        self.addCleanup(setting.disable)
        self.client.force_login(self.teacher)

    def post(self, url, data=None, client=None):
        return (client or self.client).post('/api/' + url, json.dumps(data or {}), content_type='application/json')

    def payload(self):
        return {'title': 'Новое задание', 'topic': 'Тема', 'subject_id': self.subject.id,
                'description': 'Разберите пример и выберите ответ.',
                'questions': [{'title': '2 + 3?', 'options': [{'id': 'a', 'text': '5'}, {'id': 'b', 'text': '6'}], 'correct_option': 'a'}]}

    def png(self):
        target = io.BytesIO()
        Image.new('RGB', (12, 8), 'green').save(target, 'PNG')
        return target.getvalue()

    def upload(self, data=None, name='условие.png', mime='image/png', client=None):
        return (client or self.client).post(f'/api/tests/{self.work.id}/attachments',
            {'file': SimpleUploadedFile(name, self.png() if data is None else data, content_type=mime)})

    def assign(self):
        return Assignment.objects.create(test=self.work, classroom=self.classroom, student=self.student)

    def test_creation_owns_work_and_suppresses_keys_in_bootstrap(self):
        result = self.post('tests', self.payload() | {'owner': self.other.id}).json()
        work = Test.objects.get(pk=result['id'])
        self.assertEqual(work.owner, self.teacher)
        response = self.client.get('/api/bootstrap')
        self.assertNotIn('correct_option', response.content.decode())
        catalog = response.json()['dataset']['catalog']
        self.assertEqual({w['test_id'] for w in catalog}, {work.id, self.work.id})
        self.assertTrue(all(w['editable'] for w in catalog))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get('/api/bootstrap').json()['dataset']['catalog'], [])
        self.assertEqual(self.client.get(f'/api/tests/{work.id}/edit').status_code, 404)

    def test_only_teacher_can_author_and_schema_is_bounded(self):
        self.client.force_login(self.student)
        self.assertEqual(self.post('tests', self.payload()).status_code, 403)
        self.client.force_login(self.teacher)
        broken = [[], [{}], [self.payload()['questions'][0] | {'correct_option': 'z'}],
                  [self.payload()['questions'][0] | {'options': [{'id': 'a', 'text': '1'}, {'id': 'a', 'text': '2'}]}]]
        for questions in broken:
            self.assertEqual(self.post('tests', self.payload() | {'questions': questions}).status_code, 400)
        self.assertEqual(self.post('tests', self.payload() | {'description': 'x' * 20001}).status_code, 400)
        self.assertEqual(Test.objects.count(), 1)

    def test_work_edit_replaces_questions_and_preserves_materials(self):
        attachment = self.upload().json()
        response = self.client.get(f'/api/tests/{self.work.id}/edit')
        self.assertEqual(response.json()['questions'][0]['correct_option'], 'a')
        self.assertEqual(response.json()['attachments'][0]['id'], attachment['id'])
        self.assertEqual(self.post(f'tests/{self.work.id}/edit', self.payload()).status_code, 200)
        self.assertEqual(self.work.questions.get().title, '2 + 3?')
        self.assertFalse(Question.objects.filter(pk=self.question.pk).exists())
        self.assertEqual(self.work.attachments.count(), 1)

    def test_assigned_work_is_immutable_and_student_receives_materials(self):
        attachment = self.upload().json()
        self.assign()
        for url, data in [(f'tests/{self.work.id}/edit', self.payload()),
                          (f'tests/{self.work.id}/delete', {}),
                          (f'attachments/{attachment["id"]}/delete', {})]:
            self.assertEqual(self.post(url, data).status_code, 409)
        self.assertEqual(self.upload().status_code, 409)
        self.assertEqual(self.client.get(f'/api/tests/{self.work.id}/edit').status_code, 409)
        self.client.force_login(self.student)
        response = self.client.get('/api/bootstrap')
        work = response.json()['dataset']['reports'][0]['tests'][0]
        self.assertEqual(work['attachments'][0]['id'], attachment['id'])
        self.assertEqual(work['description'], 'Прочитайте условие.')
        self.assertNotIn('correct_option', response.content.decode())
        self.assertFalse(work['editable'])

    def test_legacy_catalog_is_visible_only_in_demo_mode(self):
        legacy = Test.objects.create(subject=self.subject, title='Демо', topic='Демо')
        self.assertNotIn(legacy.id, {w['test_id'] for w in self.client.get('/api/bootstrap').json()['dataset']['catalog']})
        with override_settings(DEMO_MODE=True):
            self.assertIn(legacy.id, {w['test_id'] for w in self.client.get('/api/bootstrap').json()['dataset']['catalog']})
        self.assertEqual(self.post('assign', {'class_id': self.classroom.id, 'test_id': legacy.id}).status_code, 404)

    def test_foreign_teacher_cannot_assign_work_even_with_matching_subject(self):
        other_class = Classroom.objects.create(name='Чужой класс', subject=self.subject, teacher=self.other)
        Membership.objects.create(classroom=other_class, student=self.outsider)
        self.client.force_login(self.other)
        self.assertEqual(self.post('assign', {'test_id': self.work.id, 'class_id': other_class.id}).status_code, 404)

    def test_image_type_is_detected_and_original_name_cannot_control_storage(self):
        response = self.upload(name='../<script>\u202e.php', mime='application/octet-stream')
        self.assertEqual(response.status_code, 200)
        attachment = Attachment.objects.get()
        self.assertEqual(attachment.mime, 'image/png')
        self.assertTrue(attachment.name.endswith('.png'))
        self.assertNotIn('\u202e', attachment.name)
        self.assertNotIn('/', attachment.name)
        self.assertRegex(attachment.storage_name, r'^[0-9a-f]{48}\.bin$')
        self.assertEqual(list(Path(self.directory.name).iterdir()), [Path(self.directory.name) / attachment.storage_name])
        self.assertEqual((Path(self.directory.name) / attachment.storage_name).stat().st_mode & 0o777, 0o600)

    def test_html_svg_spoofed_images_and_corrupt_media_are_rejected(self):
        for data, name, mime in [(b'<html><script>alert(1)</script>', 'safe.png', 'image/png'),
                                 (b'<svg onload="alert(1)"></svg>', 'safe.svg', 'image/svg+xml'),
                                 (b'\x89PNG\r\n\x1a\ninvalid', 'broken.png', 'image/png'),
                                 (b'ID3broken', 'broken.mp3', 'audio/mpeg')]:
            self.assertIn(self.upload(data, name, mime).status_code, [400, 415])
        self.assertEqual(Attachment.objects.count(), 0)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_tiff_disguised_as_jpeg_is_rejected_before_image_decode(self):
        source = io.BytesIO()
        Image.new('I', (2, 2), 7).save(source, 'TIFF')
        # Ordinary harmless pixels: exercise the format boundary, not the advisory crash.
        with patch.object(uploads.Image, 'open') as decode:
            response = self.upload(source.getvalue(), 'photo.jpg', 'image/jpeg')
        self.assertEqual(response.status_code, 415)
        decode.assert_not_called()
        self.assertEqual(Attachment.objects.count(), 0)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_png_with_invalid_chunk_checksum_is_a_validation_error(self):
        broken = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a9WQAAAAASUVORK5CYII=')
        response = self.upload(broken)
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.json())
        self.assertEqual(Attachment.objects.count(), 0)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_image_cleaning_removes_metadata_and_preserves_transparency(self):
        from PIL.PngImagePlugin import PngInfo
        picture = Image.new('P', (4, 4), 0)
        metadata = PngInfo()
        metadata.add_text('Comment', 'private image comment')
        source = io.BytesIO()
        picture.save(source, 'PNG', transparency=0, pnginfo=metadata)
        self.assertEqual(self.upload(source.getvalue()).status_code, 200)
        attachment = Attachment.objects.get()
        with Image.open(Path(self.directory.name) / attachment.storage_name) as cleaned:
            self.assertNotIn('Comment', cleaned.info)
            self.assertEqual(cleaned.getpixel((0, 0))[3], 0)

    def test_upgrade_rotates_only_old_short_invites(self):
        old = Classroom.objects.create(name='Старый класс', teacher=self.teacher, subject=self.subject,
                                       invite_code='0123456789')
        current_code, current_expiry = self.classroom.invite_code, self.classroom.invite_expires_at
        migrate = importlib.import_module('school.migrations.0003_rotate_legacy_invites')
        migrate.rotate_legacy_invites(apps, None)
        old.refresh_from_db()
        self.classroom.refresh_from_db()
        self.assertRegex(old.invite_code, r'^[0-9A-F]{32}$')
        self.assertNotEqual(old.invite_code, '0123456789')
        self.assertEqual(self.classroom.invite_code, current_code)
        self.assertEqual(self.classroom.invite_expires_at, current_expiry)

    def test_attachment_access_requires_assignment_not_just_class_membership(self):
        attachment = self.upload().json()
        url = attachment['url']
        self.assertEqual(Client().get(url).status_code, 401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.upload().status_code, 404)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assign()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(b''.join(response.streaming_content)[:8], b'\x89PNG\r\n\x1a\n')

    def test_media_stream_supports_ranges_and_rejects_invalid_range(self):
        attachment = self.upload().json()
        response = self.client.get(attachment['url'], HTTP_RANGE='bytes=0-7')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(b''.join(response.streaming_content), b'\x89PNG\r\n\x1a\n')
        for value in ['bytes=999999-', 'bytes=8-1', 'bytes=-0', 'bytes=0-1,4-7', 'bytes=' + '9' * 100 + '-']:
            self.assertEqual(self.client.get(attachment['url'], HTTP_RANGE=value).status_code, 416)
        head = self.client.head(attachment['url'])
        self.assertEqual(head.status_code, 200)
        self.assertEqual(b''.join(head.streaming_content), b'')

    def test_pdf_downloads_as_attachment_and_wav_is_recognized(self):
        pdf = self.upload(b'%PDF-1.7\nminimal test fixture\n%%EOF\n', 'лист.pdf', 'application/pdf').json()
        response = self.client.get(pdf['url'])
        self.assertTrue(response['Content-Disposition'].startswith('attachment;'))
        response.close()
        data = io.BytesIO()
        with wave.open(data, 'wb') as recording:
            recording.setnchannels(1)
            recording.setsampwidth(2)
            recording.setframerate(8000)
            recording.writeframes(b'\x00\x00' * 80)
        audio = self.upload(data.getvalue(), 'запись.wav', 'audio/wav')
        self.assertEqual(audio.status_code, 200)
        self.assertEqual(audio.json()['kind'], 'audio')

    def test_quota_and_size_failures_do_not_leave_files(self):
        with patch.object(uploads, 'MAX_FILE_BYTES', 8):
            self.assertEqual(self.upload().status_code, 413)
        with patch.object(uploads, 'MAX_TEST_BYTES', 8):
            self.assertEqual(self.upload().status_code, 409)
        with patch.object(uploads, 'MAX_OWNER_BYTES', 8):
            self.assertEqual(self.upload().status_code, 409)
        self.assertEqual(Attachment.objects.count(), 0)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_delete_unassigned_work_cleans_its_files_after_commit(self):
        self.upload()
        self.assertEqual(len(list(Path(self.directory.name).iterdir())), 1)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.post(f'tests/{self.work.id}/delete').status_code, 200)
        self.assertFalse(Test.objects.filter(pk=self.work.pk).exists())
        self.assertEqual(Attachment.objects.count(), 0)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_global_storage_limit_and_free_space_reserve_are_enforced(self):
        with override_settings(UPLOAD_TOTAL_BYTES=8):
            self.assertEqual(self.upload().status_code, 409)
        usage = type('Usage', (), {'free': 1})()
        with patch.object(uploads.shutil, 'disk_usage', return_value=usage):
            self.assertEqual(self.upload().status_code, 409)
        self.assertEqual(Attachment.objects.count(), 0)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_upload_and_delete_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.teacher)
        self.assertEqual(self.upload(client=client).status_code, 403)
        token = client.get('/api/bootstrap').json()['csrf']
        response = client.post(f'/api/tests/{self.work.id}/attachments',
            {'file': SimpleUploadedFile('image.png', self.png(), content_type='image/png')}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.post(f'attachments/{response.json()["id"]}/delete', client=client).status_code, 403)
