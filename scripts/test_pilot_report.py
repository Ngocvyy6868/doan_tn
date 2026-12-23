import unittest
from math import log2
from pilot_report import metrics, average


class RankingMetrics(unittest.TestCase):
    def test_position_and_duplicates(self):
        result = metrics(['x','x','a','b'],['a','b','c'])
        self.assertAlmostEqual(result['MRR'],0.5)
        self.assertAlmostEqual(result['P@3'],2/3)
        self.assertAlmostEqual(result['R@3'],2/3)
        self.assertAlmostEqual(result['NDCG@3'],(1/log2(3)+0.5)/(1+1/log2(3)+0.5))
        self.assertEqual(result['NDCG@1'],0)

    def test_empty_and_short_lists(self):
        self.assertEqual(metrics(['x'],[]),{})
        self.assertEqual(metrics([],['x'])['MRR'],0)
        self.assertEqual(average([{},metrics(['x'],['x'])])['P@5'],0.2)
        self.assertEqual(metrics(['x'],['x'])['NDCG@5'],1)
