import json
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.management import call_command
from django.http import JsonResponse
from django.test import Client, RequestFactory, TestCase, override_settings
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from .models import User, Subject, Classroom, Membership, Test, PasswordResetDelivery, RateLimit
from .security import TrustedProxyMiddleware, allow_request, rate_key


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'], DEMO_MODE=False)
class SecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user(username='teacher@example.test', email='teacher@example.test', password='Classroom phrase 42!', role='teacher')
        cls.other = User.objects.create_user(username='other@example.test', email='other@example.test', password='Another phrase 42!', role='teacher')
        cls.student = User.objects.create_user(username='student@example.test', email='student@example.test', password='Student phrase 42!', role='student')
        cls.demo = User.objects.create_user(username='demo@example.test', email='demo@example.test', password='KonturDemo2026!', role='teacher', is_demo=True)
        cls.subject = Subject.objects.create(id='math', name='Математика', symbol='∑')
        cls.classroom = Classroom.objects.create(teacher=cls.teacher, subject=cls.subject, name='Мой класс')
        cls.demo_class = Classroom.objects.create(teacher=cls.demo, subject=cls.subject, name='Демо класс')

    def post(self, url, data=None, client=None):
        return (client or self.client).post('/api/'+url, data=json.dumps(data or {}), content_type='application/json')

    def test_password_spaces_are_preserved_and_minimum_is_enforced(self):
        body = {'email':'new@example.test', 'password':'  A long passphrase 42!  ', 'role':'student', 'first_name':'Имя', 'last_name':'Фамилия'}
        self.assertEqual(self.post('register', body).status_code, 200)
        user = User.objects.get(email=body['email'])
        self.assertTrue(user.check_password(body['password']))
        self.assertFalse(user.check_password(body['password'].strip()))
        self.post('logout')
        self.assertEqual(self.post('login', {'email':body['email'], 'password':body['password']}).status_code, 200)
        self.assertEqual(self.post('register', body|{'email':'short@example.test','password':'StrongPass123!'}).status_code, 400)

    def test_demo_login_and_existing_session_are_blocked_when_demo_is_off(self):
        self.assertEqual(self.post('login', {'email':self.demo.email, 'password':'KonturDemo2026!'}).status_code, 401)
        self.client.force_login(self.demo)
        self.assertIsNone(self.client.get('/api/bootstrap').json()['user'])
        self.assertEqual(self.client.get('/api/bootstrap').json()['demo_profiles'], [])

    def test_demo_invitation_and_expired_invitation_cannot_join_or_register(self):
        self.client.force_login(self.student)
        self.assertEqual(self.post('join', {'invite_code':self.demo_class.invite_code}).status_code, 404)
        Classroom.objects.filter(pk=self.classroom.pk).update(invite_expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.post('join', {'invite_code':self.classroom.invite_code}).status_code, 404)
        body = {'email':'invited@example.test','password':'Long student phrase42!','role':'student','first_name':'Имя','last_name':'Фамилия','invite_code':self.classroom.invite_code}
        self.assertEqual(self.post('register', body).status_code, 404)
        self.assertFalse(User.objects.filter(email=body['email']).exists())

    def test_only_owner_can_rotate_and_old_code_stops_working(self):
        url=f'classes/{self.classroom.id}/invite/rotate'
        self.client.force_login(self.student)
        self.assertEqual(self.post(url).status_code,403)
        self.client.force_login(self.other)
        self.assertEqual(self.post(url).status_code,404)
        self.client.force_login(self.teacher)
        new=self.post(url).json()['invite_code']
        self.assertEqual(len(new),32)
        self.assertNotEqual(new,self.classroom.invite_code)
        self.client.force_login(self.student)
        self.assertEqual(self.post('join',{'invite_code':self.classroom.invite_code}).status_code,404)
        self.assertEqual(self.post('join',{'invite_code':new.lower()}).status_code,200)

    def test_non_demo_cannot_assign_shared_legacy_catalog(self):
        legacy=Test.objects.create(subject=self.subject,title='Legacy',topic='Math')
        Membership.objects.create(classroom=self.classroom,student=self.student)
        self.client.force_login(self.teacher)
        self.assertEqual(self.post('assign',{'class_id':self.classroom.id,'test_id':legacy.id}).status_code,404)
        self.assertEqual(self.client.get('/api/bootstrap').json()['dataset']['catalog'],[])

    def test_failed_registration_attempts_remain_rate_limited(self):
        for _ in range(40):
            self.assertEqual(self.post('register',{'email':'bad@example.test','role':'admin'}).status_code,400)
        self.assertEqual(self.post('register',{'email':'bad@example.test','role':'admin'}).status_code,429)

    def test_rate_limit_has_fixed_window_and_survives_cache_clear(self):
        from django.core.cache import cache
        self.assertTrue(allow_request('example','client',limit=2))
        cache.clear()
        self.assertTrue(allow_request('example','client',limit=2))
        self.assertFalse(allow_request('example','client',limit=2))
        RateLimit.objects.filter(pk=rate_key('example','client')).update(window_start=timezone.now()-timedelta(minutes=16))
        self.assertTrue(allow_request('example','client',limit=2))

    def test_login_has_account_limit_across_ips_and_success_clears_it(self):
        for n in range(10):
            response=self.client.post('/api/login',data=json.dumps({'email':self.student.email,'password':'wrong'}),content_type='application/json',REMOTE_ADDR=f'192.0.2.{n+1}')
            self.assertEqual(response.status_code,401)
        self.assertEqual(self.post('login',{'email':self.student.email,'password':'Student phrase 42!'}).status_code,429)
        RateLimit.objects.filter(pk=rate_key('login-account',self.student.email)).update(window_start=timezone.now()-timedelta(minutes=16))
        self.assertEqual(self.post('login',{'email':self.student.email,'password':'Student phrase 42!'}).status_code,200)
        self.assertFalse(RateLimit.objects.filter(pk=rate_key('login-account',self.student.email)).exists())

    def test_json_body_size_and_security_headers(self):
        response=self.post('login',{'email':'x'*2100000})
        self.assertEqual(response.status_code,413)
        response=self.client.get('/api/bootstrap')
        self.assertIn("script-src 'self'",response['Content-Security-Policy'])
        self.assertEqual(response['X-Frame-Options'],'DENY')
        self.assertEqual(response['X-Content-Type-Options'],'nosniff')
        self.assertEqual(response['Referrer-Policy'],'no-referrer')
        self.assertIn('no-store',response['Cache-Control'])

    @override_settings(TRUST_PROXY=True,TRUSTED_PROXIES=['10.0.0.0/8'],SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https'))
    def test_forwarded_identity_only_accepted_from_configured_proxy(self):
        middleware=TrustedProxyMiddleware(lambda request:JsonResponse({'ip':request.client_ip,'secure':request.is_secure()}))
        factory=RequestFactory()
        direct=factory.get('/',REMOTE_ADDR='192.0.2.1',HTTP_X_REAL_IP='1.1.1.1',HTTP_X_FORWARDED_PROTO='https')
        trusted=factory.get('/',REMOTE_ADDR='10.1.2.3',HTTP_X_REAL_IP='192.0.2.2',HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(json.loads(middleware(direct).content),{'ip':'192.0.2.1','secure':False})
        self.assertEqual(json.loads(middleware(trusted).content),{'ip':'192.0.2.2','secure':True})

    @override_settings(PASSWORD_RESET_AVAILABLE=False)
    def test_reset_unavailable_is_explicit_and_does_not_queue(self):
        self.assertFalse(self.client.get('/api/bootstrap').json()['password_reset_available'])
        self.assertEqual(self.post('auth/password-reset',{'email':self.student.email}).status_code,503)
        self.assertEqual(PasswordResetDelivery.objects.count(),0)

    @override_settings(PASSWORD_RESET_AVAILABLE=True,EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',PUBLIC_URL='https://school.example',DEFAULT_FROM_EMAIL='school@example.test')
    def test_recovery_queues_identical_response_and_sends_only_to_known_user(self):
        known=self.post('auth/password-reset',{'email':self.student.email})
        unknown=self.post('auth/password-reset',{'email':'absent@example.test'})
        self.assertEqual(known.json(),unknown.json())
        self.assertEqual(PasswordResetDelivery.objects.count(),2)
        self.assertEqual(len(mail.outbox),0)
        call_command('deliver_mail',stdout=StringIO())
        self.assertEqual(len(mail.outbox),1)
        self.assertIn('https://school.example/#reset/',mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to,[self.student.email])
        self.assertEqual(PasswordResetDelivery.objects.filter(processed_at__isnull=False).count(),2)

    def test_reset_token_is_one_time_and_invalidates_old_sessions(self):
        self.client.force_login(self.student)
        old_cookie=self.client.cookies['sessionid'].value
        token=default_token_generator.make_token(self.student)
        payload={'uid':urlsafe_base64_encode(force_bytes(self.student.id)),'token':token,'password':'A changed long phrase42!'}
        self.assertEqual(self.post('auth/password-reset/confirm',payload).status_code,200)
        self.assertEqual(self.post('auth/password-reset/confirm',payload).status_code,400)
        other=Client();other.cookies['sessionid']=old_cookie
        self.assertIsNone(other.get('/api/bootstrap').json()['user'])
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password(payload['password']))

    @override_settings(PASSWORD_RESET_AVAILABLE=True)
    def test_reset_rate_limit_and_queue_failure_are_bounded(self):
        for _ in range(5):
            self.assertEqual(self.post('auth/password-reset',{'email':self.student.email}).status_code,200)
        self.assertEqual(PasswordResetDelivery.objects.count(),3)
        delivery=PasswordResetDelivery.objects.first()
        with patch('school.management.commands.deliver_mail.send_mail',side_effect=RuntimeError('sensitive mail content')):
            errors=StringIO()
            call_command('deliver_mail',stdout=StringIO(),stderr=errors)
        delivery.refresh_from_db()
        self.assertEqual(delivery.attempts,1)
        self.assertIsNone(delivery.processed_at)
        self.assertNotIn('sensitive mail content',errors.getvalue())
        self.assertNotIn(self.student.email,errors.getvalue())


    @override_settings(MAX_USERS=4)
    def test_registration_respects_server_account_limit(self):
        body={'email':'excess@example.test','password':'Strong new student phrase42!','role':'student','first_name':'Имя','last_name':'Фамилия'}
        self.assertEqual(self.post('register',body).status_code,409)
        self.assertFalse(User.objects.filter(email=body['email']).exists())
