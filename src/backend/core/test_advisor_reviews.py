from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.cache import cache
from .advisor_reviews import clarification_reply
from .models import AdvisorReview


class ReviewTests(TestCase):
    url = '/api/admin/advisor-reviews/'

    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(username='reviewer',is_staff=True)
        self.client.force_login(self.user)
        self.item = {'id':'vague-003','reference':'Anh muốn dùng máy làm gì?'}

    def save(self,*items,**kw):
        return self.client.post(self.url,{'items':items,**kw},content_type='application/json')

    def test_import_and_chat(self):
        self.save(self.item,import_local=True)
        self.save({**self.item,'reference':'stale'},import_local=True)
        self.assertEqual(AdvisorReview.objects.count(),1)
        result=self.client.post('/api/chat/',{'message':'Có bộ nào ngon không SHOP?'},content_type='application/json')
        self.assertEqual(result.json()['answer'],self.item['reference'])
        self.assertIsNone(clarification_reply('Có bộ nào ngon không shop',{'sheet':{'ngan_sach':20000000}}))
        self.assertIsNone(clarification_reply('Có bộ nào ngon không shop 20 triệu',{}))

    def test_conflict_and_resolution(self):
        r=self.save(self.item,{'id':'vague-019','reference':'Khác'},import_local=True)
        self.assertEqual(len(r.json()['conflicts']),2)
        self.assertIsNone(clarification_reply('Có bộ nào ngon không shop',{}))
        self.assertEqual(self.save(self.item).status_code,409)
        r=self.save({**self.item,'revision':1,'preferred':True})
        self.assertEqual(r.json()['live'],['vague-003'])

    def test_staff(self):
        self.client.logout()
        self.assertEqual(self.save(self.item).status_code,403)
