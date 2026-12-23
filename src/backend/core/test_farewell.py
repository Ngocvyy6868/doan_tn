import unittest

from .farewell import farewell, is_thanks


class FarewellTests(unittest.TestCase):
    def test_thanks(self):
        for text in ['Cảm ơn', 'Dạ, em cảm ơn shop nhiều ạ! 🙏', 'ok cam on', 'Thanks shop']:
            self.assertTrue(is_thanks(text), text)

    def test_follow_up(self):
        for text in ['Cảm ơn, shop có bán Xeon không?', 'Thanks, đổi CPU', 'Không cảm ơn']:
            self.assertFalse(is_thanks(text), text)

    def test_invitation(self):
        state = {'sheet': {'ngan_sach': 20000000}}
        for invite in [True, False]:
            result, after = farewell(state, invite)
            self.assertIs(after, state)
            self.assertIn('Tạm biệt', result['answer'])
            self.assertEqual('👎 Không hữu ích' in result['answer'], invite)
