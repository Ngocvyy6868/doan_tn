from django.test import SimpleTestCase
from .advisor.pipeline import respond
from .advisor.intent import detect
from .test_advisor import fixture


class IntentTests(SimpleTestCase):
    def test_pasted_names_resolve_without_prefixes(self):
        cpu, board = fixture()[:2]
        cpu.update(name='CPU Intel Core i3-12100F')
        board.update(name='Mainboard ASUS PRIME B660M-A')
        result,_ = respond('1. Intel Core i3 12100F\n• ASUS Prime B660M-A',[],[cpu,board],[],{},self.fail)
        self.assertEqual(result['products'],[cpu,board])
        self.assertEqual(result['total'],cpu['price']+board['price'])

    def test_pasted_alternatives_exclude_wrong_variant_and_stock(self):
        gpu = next(p for p in fixture() if p['cat']=='gpu')
        a = {**gpu,'name':'ASUS RTX 4060 8 GB','price':5000000}
        b = {**a,'name':'MSI RTX4060 8GB','id':'b','price':4900000}
        catalog = [a,b,{**a,'id':'ti','name':'ASUS RTX4060 Ti 8GB'}, {**a,'id':'empty','stock':0}]
        result,_ = respond('RTX4060 8GB',[],catalog,[],{},self.fail)
        self.assertEqual(result['products'],[b,a])
        self.assertEqual(result['stage'],'lookup')
        cpu = {**fixture()[0],'name':'AMD Ryzen 5 5600X'}
        result,_ = respond('R5 5600X\nRTX4060 8GB\nMón chưa rõ',[],catalog+[cpu],[],{},self.fail)
        self.assertEqual(result['total'],cpu['price'])
        self.assertEqual(result['part_options'][0]['products'],[b,a])
        self.assertIn('Món chưa rõ',result['errors'][0])
        self.assertFalse(result['can_add_to_cart'])

    def test_pasted_ram_and_natural_question(self):
        from .advisor.requested_build import requested_parts,matches
        ram = next(p for p in fixture() if p['cat']=='ram')
        ram['name']='Kingston 32GB (2 x 16 GB) DDR5'
        self.assertFalse(matches(ram,'16GB DDR5'))
        self.assertEqual(requested_parts('Mình muốn build PC RTX 4060 20tr',[ram]),[])
        self.assertEqual(requested_parts('Giá RTX 4060 bao nhiêu?',[ram]),[])

    def test_explicit_turns(self):
        for message, intent in [
            ('Mình muốn nâng cấp CPU','upgrade'), ('Thời tiết hôm nay','out_of_scope'),
            ('So sánh CPU và RAM','compare'), ('CPU tương thích với mainboard không?', 'compatibility'),
            ('Giá ROG STRIX Z490-E bao nhiêu?', 'price_lookup'), ('Xeon còn hàng không?', 'stock_lookup'),
            ('Liệt kê giúp mình card đồ họa 16GB VRAM đang bán','product_lookup'),
            ('Lắp PC giá 25 triệu chơi game',None)]:
            self.assertEqual(detect(message),intent,message)

    def test_metadata_followup(self):
        ssd = next(p for p in fixture() if p['cat']=='ssd')
        ssd['specs']['capacity_gb'] = 2048
        other = {**ssd,'id':'small','specs':{'interface':'nvme','capacity_gb':512}}
        state = {'sheet':{'ngan_sach':25000000}, 'recommended':True}
        for message in ['Shop có SSD NVMe 2 TB nào không?', 'Giá mẫu này bao nhiêu?']:
            result,state = respond(message,[],[ssd,other],[],state,self.fail)
            self.assertEqual(result['products'],[ssd])
            self.assertIn('còn 3 sản phẩm',result['answer'])
            self.assertEqual(state['sheet']['ngan_sach'],25000000)

    def test_compatibility_checks(self):
        result,_ = respond('CPU tương thích với mainboard không?',[],fixture(),[],{},self.fail)
        self.assertTrue(result['checks'])
        self.assertFalse(result['can_add_to_cart'])
