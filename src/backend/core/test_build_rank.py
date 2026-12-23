from unittest import TestCase
from .advisor.build_rank import rerank_parts


class BuildRankTests(TestCase):
    def test_display_gpu_excluded_from_creative_build(self):
        from .advisor.assembly import suits_group
        self.assertFalse(suits_group(dict(cat='gpu',name='Asus GeForce 710 2G EVO'), 'creative'))
        self.assertTrue(suits_group(dict(cat='gpu',name='GeForce RTX 3060'), 'creative'))

    def test_capacity_and_no_loss_of_candidates(self):
        parts = {str(i): dict(cat='ram', price=1500000, specs={'capacity_gb': 8})
                 for i in range(10)}
        parts['1']['specs']['capacity_gb'] = 32
        order = list(parts)
        ranked = rerank_parts(order, parts, dict(muc_dich='video', ngan_sach=40000000))
        self.assertEqual(ranked[0], '1')
        self.assertCountEqual(ranked, order)
        self.assertEqual(ranked[8:], order[8:])
        self.assertEqual(order[0], '0')

    def test_no_reranking_for_mixed_categories_or_unknown_budget(self):
        parts = {'a': {'cat':'cpu'}, 'b': {'cat':'ssd'}}
        for sheet in ({}, dict(muc_dich='gaming', ngan_sach=30000000)):
            self.assertEqual(rerank_parts(list(parts), parts, sheet), ['a','b'])
