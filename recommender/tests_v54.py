from unittest import TestCase
from .collaborative_filtering import collaborative_scores, collaborative_details

class AdvancedCFTests(TestCase):
    def test_single_neighbor_not_perfect(self):
        d = collaborative_details(1, {1:{1,2,4},2:{1,2,3}})
        self.assertEqual(set(d), {3})
        self.assertEqual(d[3]['support'], 1)
        self.assertTrue(0 < d[3]['score'] < 1)
    def test_item_branch(self):
        d = collaborative_details(1, {1:{1,2},2:{1,3},3:{1,3}})
        self.assertEqual(d[3]['user_score'], 0)
        self.assertGreater(d[3]['item_score'], 0)
        self.assertEqual(d[3]['support'], 2)
    def test_no_evidence(self):
        self.assertEqual(collaborative_scores(1,{1:{1,2},2:{1,3}}), ({},{}))
        self.assertEqual(collaborative_scores(1,{}), ({},{}))
    def test_seen_and_support(self):
        d = collaborative_details(1,{1:{1,2},2:{1,2,3},3:{1,2,3}})
        self.assertEqual(set(d), {3})
        self.assertEqual(d[3]['support'], 2)
        self.assertGreater(d[3]['confidence'], 1/3)
    def test_single_favorite_legacy_fallback(self):
        self.assertEqual(collaborative_scores(1,{1:{1},2:{1,2},3:{1,2}}), ({},{}))
