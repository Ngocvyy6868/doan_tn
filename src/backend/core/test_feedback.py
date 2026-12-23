from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.core.cache import cache
from .models import ChatMessage, ChatSession, ChatFeedback, SupportCase
from .knowledge import knowledge_reply, vectors
from .support_cases import normalize


class FeedbackTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user=get_user_model().objects.create_user(username='buyer')
        self.staff=get_user_model().objects.create_user(username='agent',is_staff=True)
        self.client.force_login(self.user)
        self.session=ChatSession.objects.create(user=self.user)
        self.q=ChatMessage.objects.create(session=self.session,role='user',text='Shop có bán laptop không?')
        self.a=ChatMessage.objects.create(session=self.session,role='assistant',text='Sai')
        self.admin=Client()
        self.admin.force_login(self.staff)
        self.url='/api/admin/chat-feedback/'
        self.vote='/api/chat/feedback/'
        self.data={'message_id':self.a.pk,'helpful':False,'note':'Chưa đúng'}
        self.publish={'question':self.q.text,'reference':'Shop chỉ bán linh kiện.','action':'publish'}

    def post(self,client,url,data):
        return client.post(url,data,content_type='application/json')

    def test_ownership(self):
        self.assertEqual(self.post(self.admin,self.vote,self.data).status_code,404)
        self.assertEqual(self.post(self.client,self.vote,dict(self.data,message_id=self.q.pk)).status_code,404)
        self.assertEqual(self.client.get(self.url).status_code,403)
        secure=Client(enforce_csrf_checks=True)
        secure.force_login(self.user)
        self.assertEqual(self.post(secure,self.vote,self.data).status_code,403)
        self.assertFalse(ChatFeedback.objects.exists())

    def test_review_then_reuse(self):
        for _ in range(2):
            self.assertEqual(self.post(self.client,self.vote,self.data).status_code,200)
        self.assertEqual(ChatFeedback.objects.count(),1)
        r=self.admin.get(self.url).json()['results'][0]
        self.assertEqual((r['question'],r['answer']),(self.q.text,'Sai'))
        self.assertFalse(SupportCase.objects.exists())
        payload=dict(self.publish,id=r['id'],revision=r['revision'])
        self.assertEqual(self.post(self.admin,self.url,payload).status_code,200)
        self.assertEqual(self.admin.get(self.url).json()['counts']['closed'],1)
        response=self.post(self.client,'/api/chat/',{'message':'Có máy tính xách tay không?'}).json()
        self.assertEqual(response['answer'],payload['reference'])
        self.assertEqual(response['knowledge']['method'],'alias')
        self.post(self.client,self.vote,{'message_id':response['message_id'],'helpful':True})
        self.assertTrue(self.client.get('/api/chat/').json()['history'][-1]['helpful'])
        self.assertEqual(self.admin.get(self.url).json()['counts']['positive'],1)
        SupportCase.objects.update(approved=False)
        self.assertIsNone(knowledge_reply(self.q.text,{}))

    def test_changed_vote_and_close(self):
        self.post(self.client,self.vote,self.data)
        r=self.admin.get(self.url).json()['results'][0]
        self.post(self.client,self.vote,dict(self.data,helpful=True))
        self.assertEqual(self.post(self.admin,self.url,dict(r,action='close')).status_code,409)
        self.post(self.client,self.vote,self.data)
        r=self.admin.get(self.url).json()['results'][0]
        self.assertEqual(self.post(self.admin,self.url,dict(r,action='close')).status_code,200)
        self.assertFalse(SupportCase.objects.exists())

    def test_replace_requires_current_version(self):
        SupportCase.objects.create(**normalize(dict(question=self.q.text,reference='Cũ',source='manual')))
        self.post(self.client,self.vote,self.data)
        r=self.admin.get(self.url).json()['results'][0]
        payload=dict(r,**self.publish)
        conflict=self.post(self.admin,self.url,payload)
        self.assertEqual(conflict.status_code,409)
        self.assertEqual(self.post(self.admin,self.url,dict(payload,replace_version=conflict.json()['version'])).status_code,200)
        self.assertEqual(SupportCase.objects.get().reference,self.publish['reference'])

    @override_settings(ADVISOR_RETRIEVAL='hybrid')
    @patch('core.knowledge.embed',side_effect=[[[1,0]],[[0.92,0.39]]])
    def test_semantic_and_guards(self,embed):
        vectors.cache_clear()
        self.addCleanup(vectors.cache_clear)
        SupportCase.objects.create(**normalize(dict(question='Cách đổi trả sản phẩm?',reference='Liên hệ shop.',source='manual')))
        self.assertEqual(knowledge_reply('Thủ tục đổi trả hàng',{})[0]['knowledge']['method'],'semantic')
        for text in ['Giá laptop bao nhiêu?', 'SSD còn hàng không?', 'Sạc laptop', 'CPU 10600K']:
            self.assertIsNone(knowledge_reply(text,{}))
        self.assertEqual(embed.call_count,2)
