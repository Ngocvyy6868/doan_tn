import unittest

from sync_advisor_reviews import merge_reviews


class ReviewSyncTests(unittest.TestCase):
    def setUp(self):
        self.rows = {'a': {'id': 'a', 'messages': ['one', 'two'], 'reference': 'old',
                           'relevant_product_ids': ['old-sku']}}
        self.review = dict(case_id='a', reference='approved', product_ids=[], revision=2)

    def test_admin_replaces_stale_labels_without_changing_source(self):
        row, = merge_reviews(self.rows, [self.review])
        self.assertEqual(row['messages'], ['one', 'two'])
        self.assertEqual(row['reference'], 'approved')
        self.assertEqual(row['relevant_product_ids'], [])
        self.assertEqual(row['review_revision'], 2)
        self.assertEqual(row['label_status'], 'reviewed')
        self.assertEqual(self.rows['a']['reference'], 'old')

    def test_rejects_missing_blank_duplicate_and_invalid_reviews(self):
        for reviews in ([], [dict(self.review, reference=' ')], [self.review]*2,
                        [dict(self.review, product_ids=['x', 'x'])]):
            with self.assertRaises(ValueError):
                merge_reviews(self.rows, reviews)
