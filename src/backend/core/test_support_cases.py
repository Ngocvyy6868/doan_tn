import json
from django.test import TestCase,Client
from django.contrib.auth import get_user_model
from .models import SupportCase,ChatMessage,ChatSession


class SupportTests(TestCase):
    url='/api/admin/support-cases/'

    def setUp(self):
        self.user=get_user_model().objects.create_user(username='reviewer',is_staff=True)
        self.client=Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.token=self.client.get(self.url).json()['csrf']

    def post(self,**kw):
        return self.client.post(self.url,json.dumps(kw),content_type='application/json',HTTP_X_CSRFTOKEN=self.token)

    def test_staff_and_csrf(self):
        self.assertEqual(self.client.post(self.url,{}).status_code,403)
        self.user.is_staff=False
        self.user.save()
        self.assertEqual(self.client.get(self.url+'?history=').status_code,403)
        self.assertEqual(self.post(sheet='a').status_code,403)

    def test_sheet(self):
        rows=self.post(sheet='Câu hỏi\tĐáp án\tintent\nXeon?\tCó\tproduct_lookup\n XEON \t\t').json()['results']
        self.assertEqual([r['duplicate'] for r in rows],[False,True])
        self.assertFalse(SupportCase.objects.exists())
        self.assertEqual(self.post(items=rows).json(),dict(saved=1,skipped=1))
        self.assertTrue(SupportCase.objects.get().approved)
        self.assertEqual(self.post(items=rows).json()['saved'],0)
        self.assertEqual(self.post(sheet='question,reference,intent\n"SSD, RAM","a\nb",other').json()['results'][0]['reference'],'a\nb')
        self.assertEqual(self.post(sheet='a\tb\tbad').status_code,400)
        self.assertEqual(self.post(sheet='SSD, RAM?',mode='paste').json()['results'][0]['question'],'SSD, RAM?')

    def test_review(self):
        self.post(items=[dict(question='X?',source='manual',approved=True)])
        row=self.client.get(self.url).json()['results'][0]
        self.assertFalse(row['approved'])
        data=dict(id=row['id'],updated_at=row['updated_at'],items=[row])
        row['reference']='Y'
        self.assertEqual(self.post(**data).status_code,200)
        self.assertTrue(SupportCase.objects.get().approved)
        row=self.client.get(self.url).json()['results'][0]
        row['reference']='   '
        self.assertEqual(self.post(id=row['id'],updated_at=row['updated_at'],items=[row]).status_code,200)
        self.assertFalse(SupportCase.objects.get().approved)

    def test_create_with_reference(self):
        self.post(items=[dict(question='Xeon?',reference='Có',source='manual')])
        self.assertTrue(SupportCase.objects.get().approved)

    def test_history(self):
        session=ChatSession.objects.create(user=self.user)
        for role in ['assistant','user']:
            ChatMessage.objects.create(session=session,role=role,text='Xeon 0912345678 user@example.com')
        rows=self.client.get(self.url+'?history=Xeon').json()['results']
        self.assertEqual([r['question'] for r in rows],['Xeon [SĐT] [email]'])
