from unittest.mock import patch
from datetime import timedelta
from django.utils import timezone
from .models import FlashSale

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from .advisor.pipeline import respond
from .models import Customer, CustomerEvent, Product, Order, OrderItem
from .personalization import interests
from .test_advisor import fixture


class PersonalizationTests(TestCase):
    url = '/api/account/personalization/'

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('shopper')
        self.customer = Customer.objects.create(user=self.user, phone='0900000000', full_name='Test')
        Product.objects.create(external_id='cpu', payload=dict(name='Ryzen 5', brand='AMD', cat='CPU',
                                                              price=2000000, stock=1, img='/images/cpu.png'))
        self.client.force_login(self.user)

    def toggle(self, enabled):
        response = self.client.put(self.url, {'enabled': enabled}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.customer.refresh_from_db()

    def event(self, **data):
        return self.client.post(self.url, data, content_type='application/json').status_code

    def test_registration_default_and_opt_out(self):
        for index, options in enumerate([{}, {'advisor_personalization': False}]):
            client = Client()
            password = 'Survey-Forest-482!'
            result = client.post('/api/auth/register/', {
                'full_name': 'Test User', 'email': f'new{index}@example.com',
                'phone': f'098765432{index}', 'password': password,
                'password_confirmation': password, **options}, content_type='application/json')
            self.assertIn(result.status_code, (200, 201))
            self.assertEqual(client.get(self.url).json()['enabled'], index == 0)

    def test_consent_isolation_and_erasure(self):
        self.assertEqual(Client().get(self.url).status_code, 401)
        self.assertFalse(self.client.get(self.url).json()['enabled'])
        self.assertEqual(self.event(type='PRODUCT_VIEW', ids=['cpu']), 403)
        secure = Client(enforce_csrf_checks=True)
        secure.force_login(self.user)
        self.assertEqual(secure.put(self.url, {'enabled': True}, content_type='application/json').status_code, 403)
        self.toggle(True)
        other = Customer.objects.create(user=User.objects.create_user('other'), phone='0900000001',
                                        full_name='Other', advisor_personalization=True)
        self.assertEqual(self.event(type='ORDER_PLACED', ids=['cpu']), 400)
        self.assertEqual(self.event(type='PRODUCT_VIEW', ids=['unknown']), 400)
        self.assertEqual(self.event(type='VIEW_TIME', ids=['cpu'], seconds=-5), 400)
        self.assertEqual(self.event(type='CATEGORY_VIEW', category='cpu'), 200)
        self.assertEqual(self.event(type='VIEW_TIME', ids=['cpu'], seconds=30), 200)
        for kind in ('PRODUCT_VIEW', 'CART_ADD', 'SEARCH'):
            self.assertEqual(self.event(type=kind, ids=['cpu'], customer=other.pk, query='private'), 200)
        self.assertNotIn('private', str(list(self.customer.events.values('data'))))
        self.assertEqual(interests(other, fixture()), [])
        self.assertEqual(interests(self.customer, fixture()), ['cpu'])
        self.customer.events.create(type=CustomerEvent.Type.LOGIN, title='Login')
        self.toggle(False)
        self.assertEqual(list(self.customer.events.values_list('type', flat=True)), ['LOGIN'])
        self.assertEqual(self.event(type='CART_ADD', ids=['cpu']), 403)

    @patch('core.chat_views.generate', return_value={})
    def test_hints_do_not_fill_in_needs_or_leak_into_history(self, generate):
        self.toggle(True)
        self.event(type='CART_ADD', ids=['cpu'])
        result = self.client.post('/api/chat/', {'message':'Tôi muốn một bộ máy tính'},
                                  content_type='application/json').json()
        self.assertEqual(result['interest_names'], ['Ryzen 5'])
        self.assertEqual(result['promotion_names'], [])
        self.assertEqual(result['missing_info'], ['ngan_sach', 'muc_dich'])
        self.assertNotIn('interest_names', self.client.get('/api/chat/').json()['history'][-1])
        self.toggle(False)
        self.assertNotIn('interest_names', self.client.post('/api/chat/', {'message':'PC'},
                         content_type='application/json').json())

    @patch('core.chat_views.generate', return_value={})
    def test_promotions_only_during_sale_with_remaining_units(self, generate):
        self.toggle(True)
        self.event(type='CART_ADD', ids=['cpu'])
        now = timezone.now()
        sale = FlashSale.objects.create(product_external_id='cpu',quantity=1,
            starts_at=now-timedelta(hours=1),ends_at=now+timedelta(hours=1))
        def ask():
            return self.client.post('/api/chat/', {'message':'Tôi muốn một bộ máy tính'},
                                    content_type='application/json').json()['promotion_products']
        self.assertEqual(ask(), [dict(id='cpu',name='Ryzen 5',img='/images/cpu.png')])
        sale.sold=1
        sale.save()
        self.assertEqual(ask(), [])

    def test_only_delivered_orders(self):
        self.toggle(True)
        order = Order.objects.create(customer=self.customer, code='demo', subtotal=1, grand_total=1)
        OrderItem.objects.create(order=order, product_external_id='ram', quantity=1, unit_price=1, total=1)
        self.assertEqual(interests(self.customer, fixture()), [])
        order.status = Order.Status.DELIVERED
        order.save()
        self.assertEqual(interests(self.customer, fixture()), ['ram'])
        self.toggle(False)
        self.assertEqual(interests(self.customer, fixture()), [])

    @override_settings(ADVISOR_HYDE=False, ADVISOR_ASSEMBLY_TOP_K=2)
    @patch('core.advisor.pipeline.hybrid_search', return_value=(['a','b','cpu'], {}))
    @patch('core.advisor.pipeline.assemble')
    def test_soft_ranking_keeps_first_result_and_respects_explicit_request(self, build, search):
        def capture(*args, **kw):
            self.ranking = kw['retrieve'](fixture())
            return {'products': [], 'checks': [], 'can_add_to_cart': False}
        build.side_effect = capture
        for extra, expected in [({}, ['a','cpu','b']), ({'yeu_cau_khac':'CPU Intel'}, ['a','b','cpu'])]:
            replies = iter([dict(ngan_sach=20000000, muc_dich='gaming', **extra), 'OK'])
            message = 'PC chơi game 20tr' + (' CPU Intel' if extra else '')
            respond(message, [], fixture(), [], {}, lambda *a, **kw: next(replies), preferences=['cpu'])
            self.assertEqual(self.ranking, expected)
