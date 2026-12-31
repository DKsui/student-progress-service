import json
from django.contrib.auth.hashers import check_password
from django.core.cache import cache
from django.utils import timezone
from .models import RateLimit
from .security import rate_key
from django.test import Client, TestCase, override_settings
from .models import User, Subject, Classroom, Membership, Test, Question, Assignment, Attempt, Answer


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user(username='teacher@example.test', email='teacher@example.test', password='ClassroomPass42!', role='teacher', first_name='Учитель')
        cls.other = User.objects.create_user(username='other@example.test', email='other@example.test', password='OtherPassword42!', role='teacher')
        cls.student = User.objects.create_user(username='student@example.test', email='student@example.test', password='StudentPass42!', role='student')
        cls.peer = User.objects.create_user(username='peer@example.test', email='peer@example.test', password='PeerPassword42!', role='student')
        cls.subject = Subject.objects.create(id='math', name='Математика', symbol='∑')
        cls.physics = Subject.objects.create(id='physics', name='Физика', symbol='F')
        cls.classroom = Classroom.objects.create(name='7А', subject=cls.subject, teacher=cls.teacher)
        cls.foreign = Classroom.objects.create(name='8Б', subject=cls.physics, teacher=cls.other)
        Membership.objects.create(classroom=cls.classroom, student=cls.student)
        Membership.objects.create(classroom=cls.classroom, student=cls.peer)
        cls.test = Test.objects.create(owner=cls.teacher, subject=cls.subject, title='Сложение', topic='Сложение')
        cls.question = Question.objects.create(test=cls.test, title='2 + 2', order=1, options=[{'id':'A', 'text':'4'}, {'id':'B', 'text':'5'}], correct_option='A')
        cls.assignment = Assignment.objects.create(test=cls.test, classroom=cls.classroom, student=cls.student)
        cls.peer_assignment = Assignment.objects.create(test=cls.test, classroom=cls.classroom, student=cls.peer)

    def setUp(self):
        cache.clear()

    def post(self, url, data=None, client=None):
        return (client or self.client).post('/api/'+url, data=json.dumps(data or {}), content_type='application/json')

    def test_registration_hashes_password_and_does_not_grant_foreign_classes(self):
        r=self.post('register', {'email':'NEW@example.test', 'password':'MyNewPassphrase42!', 'role':'teacher', 'first_name':'Новый', 'last_name':'Учитель'})
        self.assertEqual(r.status_code, 200)
        user=User.objects.get(email='new@example.test')
        self.assertNotEqual(user.password, 'MyNewPassphrase42!')
        self.assertTrue(check_password('MyNewPassphrase42!', user.password))
        self.assertEqual(self.client.get('/api/bootstrap').json()['dataset']['classes'], [])
        self.assertFalse(user.is_staff)

    def test_registration_rejects_bad_roles_weak_password_and_duplicate_email(self):
        base={'email':'new@example.test','password':'StrongUniquePass42!','first_name':'Имя','last_name':'Фамилия','role':'teacher'}
        for change in [{'role':'admin'}, {'password':'123'}, {'email':self.student.email}, {'email':'bad-email'}]:
            self.assertEqual(self.post('register', base|change).status_code,400)

    def test_student_signup_and_join_use_invite_and_do_not_create_teaching_rights(self):
        r=self.post('register', {'email':'newstudent@example.test','password':'StrongUniquePass42!','first_name':'Новый','last_name':'Ученик','role':'student','invite_code':self.classroom.invite_code})
        self.assertEqual(r.status_code,200)
        self.assertEqual(len(self.client.get('/api/bootstrap').json()['dataset']['classes']),1)
        self.assertEqual(self.post('classes',{'name':'11А','subject_id':'math'}).status_code,403)

    def test_login_logout_invalidates_old_session_and_bad_password_is_rejected(self):
        self.assertEqual(self.post('login', {'email':self.student.email,'password':'wrong'}).status_code,401)
        self.assertEqual(self.post('login', {'email':self.student.email,'password':'StudentPass42!'}).status_code,200)
        self.assertEqual(self.client.get('/api/bootstrap').json()['user']['id'],self.student.id)
        old=self.client.cookies['sessionid'].value
        self.assertEqual(self.post('logout').status_code,200)
        other=Client();other.cookies['sessionid']=old
        self.assertIsNone(other.get('/api/bootstrap').json()['user'])
        self.assertEqual(self.post('work/'+self.assignment.id+'/start').status_code,401)

    @override_settings(DEMO_MODE=False)
    def test_anonymous_bootstrap_has_no_student_data(self):
        result=self.client.get('/api/bootstrap')
        self.assertIn('no-store',result['Cache-Control'])
        data=result.json()
        self.assertEqual(data['demo_profiles'],[])
        for key in ['users','classes','memberships','reports','catalog']:
            self.assertEqual(data['dataset'][key],[])

    def test_student_only_receives_own_reports_without_keys_or_invites(self):
        self.client.force_login(self.student)
        response=self.client.get('/api/bootstrap')
        data=response.json()['dataset']
        self.assertEqual([r['user']['user_id'] for r in data['reports']],[self.student.id])
        self.assertEqual([u['id'] for u in data['users']],[self.student.id])
        self.assertNotIn('correct_option',response.content.decode())
        self.assertNotIn('invite_code',response.content.decode())
        self.assertEqual(self.post('work/'+self.peer_assignment.id+'/start').status_code,404)

    def test_teacher_cannot_assign_to_other_teacher_class_or_wrong_subject(self):
        self.client.force_login(self.teacher)
        payload={'test_id':self.test.id,'class_id':self.foreign.id}
        self.assertEqual(self.post('assign',payload).status_code,404)
        foreign_test=Test.objects.create(owner=self.other,subject=self.physics,title='Физика',topic='Силы')
        self.assertEqual(self.post('assign',{'test_id':foreign_test.id,'class_id':self.classroom.id}).status_code,404)
        self.assertEqual(self.post('work/'+self.assignment.id+'/start').status_code,404)

    def test_teacher_can_create_class_and_assign_without_duplicates(self):
        self.client.force_login(self.teacher)
        created=self.post('classes',{'name':'9А','subject_id':'math'}).json()
        Membership.objects.create(classroom_id=created['id'],student=self.student)
        payload={'test_id':self.test.id,'class_id':created['id']}
        self.assertEqual(self.post('assign',payload).json()['created'],1)
        self.assertEqual(self.post('assign',payload).json()['created'],0)
        self.assertEqual(self.post('assign',payload|{'student_id':self.other.id}).status_code,400)

    def test_join_is_idempotent_and_invalid_code_does_not_add_membership(self):
        self.client.force_login(self.student)
        self.assertEqual(self.post('join',{'invite_code':self.foreign.invite_code}).status_code,200)
        self.assertEqual(self.post('join',{'invite_code':self.foreign.invite_code}).status_code,200)
        self.assertEqual(Membership.objects.filter(student=self.student,classroom=self.foreign).count(),1)
        self.assertEqual(self.post('join',{'invite_code':'INVALID'}).status_code,404)

    def test_draft_persists_without_revealing_correctness_and_submit_updates_report(self):
        self.client.force_login(self.student)
        aid=self.post('work/'+self.assignment.id+'/start').json()['id']
        self.assertEqual(self.post('work/'+self.assignment.id+'/start').json()['id'],aid)
        self.assertEqual(self.post('attempt/'+aid+'/save',{'answers':{self.question.id:'A'}}).status_code,200)
        report=self.client.get('/api/bootstrap').json()['dataset']['reports'][0]
        self.assertIsNone(report['tests'][0]['tasks'][0]['correct'])
        self.assertIsNone(report['tests'][0]['active_attempt']['answers'][0]['correct'])
        self.assertEqual(report['tests'][0]['active_attempt']['answers'][0]['value'],'A')
        self.assertIsNone(report['progress']['accuracy_average_percent'])
        self.assertEqual(self.post('attempt/'+aid+'/submit',{'answers':{self.question.id:'A'}}).status_code,200)
        report=self.client.get('/api/bootstrap').json()['dataset']['reports'][0]
        self.assertEqual(report['progress']['accuracy_average_percent'],100)
        self.assertEqual(report['tests'][0]['tasks'][0]['answer'],'A')
        self.assertIsNone(report['tests'][0]['active_attempt'])

    def test_submit_validates_answers_and_never_accepts_client_score(self):
        self.client.force_login(self.student)
        aid=self.post('work/'+self.assignment.id+'/start').json()['id']
        for answers in [{}, {'foreign':'A'}, {self.question.id:'C'}, {self.question.id:{'value':'A'}}]:
            self.assertEqual(self.post('attempt/'+aid+'/submit',{'answers':answers}).status_code,400)
        self.assertEqual(self.post('attempt/'+aid+'/submit',{'answers':{self.question.id:'B'},'correct':True,'accuracy_percent':100}).status_code,200)
        self.assertFalse(Answer.objects.get(attempt_id=aid).is_correct)

    def test_retry_uses_last_completed_and_submission_is_idempotent(self):
        self.client.force_login(self.student)
        aid=self.post('work/'+self.assignment.id+'/start').json()['id']
        self.post('attempt/'+aid+'/submit',{'answers':{self.question.id:'A'}})
        self.post('attempt/'+aid+'/submit',{'answers':{self.question.id:'B'}})
        self.assertTrue(Answer.objects.get(attempt_id=aid).is_correct)
        self.assertEqual(self.post('attempt/'+aid+'/save',{'answers':{self.question.id:'B'}}).status_code,409)
        second=self.post('work/'+self.assignment.id+'/start').json()['id']
        report=self.client.get('/api/bootstrap').json()['dataset']['reports'][0]
        self.assertEqual(report['progress']['accuracy_average_percent'],100)
        self.post('attempt/'+second+'/submit',{'answers':{self.question.id:'B'}})
        self.assertEqual(self.client.get('/api/bootstrap').json()['dataset']['reports'][0]['progress']['accuracy_average_percent'],0)

    def test_cannot_read_or_submit_other_students_attempt(self):
        attempt=Attempt.objects.create(assignment=self.peer_assignment)
        self.client.force_login(self.student)
        for action in ['save','submit']:
            self.assertEqual(self.post('attempt/'+attempt.id+'/'+action,{'answers':{self.question.id:'A'}}).status_code,404)

    def test_csrf_required_for_login_and_mutations(self):
        client=Client(enforce_csrf_checks=True)
        self.assertEqual(self.post('login',{'email':self.student.email,'password':'StudentPass42!'},client).status_code,403)
        token=client.get('/api/bootstrap').json()['csrf']
        r=client.post('/api/login',data=json.dumps({'email':self.student.email,'password':'StudentPass42!'}),content_type='application/json',HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code,200)
        self.assertTrue(client.cookies['sessionid']['httponly'])
        self.assertEqual(self.post('logout',client=client).status_code,403)

    def test_malformed_payloads_fail_cleanly_and_methods_are_restricted(self):
        self.assertEqual(self.client.post('/api/login',data='[]',content_type='application/json').status_code,400)
        self.assertEqual(self.client.post('/api/login',data='{',content_type='application/json').status_code,400)
        self.assertEqual(self.client.get('/api/logout').status_code,405)

    def test_login_attempts_are_limited(self):
        RateLimit.objects.create(key=rate_key('login','127.0.0.1'),window_start=timezone.now(),count=200)
        self.assertEqual(self.post('login',{'email':self.student.email,'password':'StudentPass42!'}).status_code,429)
