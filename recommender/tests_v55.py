from unittest import TestCase
from .adaptive_hybrid import hybrid_score, verification_order

class AdaptiveHybridTests(TestCase):
    def test_fallback(self):
        self.assertEqual(hybrid_score(.55), .55)
        self.assertEqual(hybrid_score(.55, .3, 0), .55)
    def test_positive_boost(self):
        self.assertGreater(hybrid_score(.55, .276, 2), .55)
    def test_bounds(self):
        for cb in (0,.5,1):
            for cf in (0,.5,1):
                self.assertTrue(cb <= hybrid_score(cb, cf, 100) <= 1)
    def test_support(self):
        self.assertGreater(hybrid_score(.5,.3,4), hybrid_score(.5,.3,2))
    def test_priority(self):
        items = [{'movie':{'id':i}, 'score':100-i, 'collaborative':i>2, 'support':2 if i>2 else 0} for i in range(1,9)]
        self.assertEqual([x['movie']['id'] for x in verification_order(items)], [3,4,5,6,1,2,7,8])
    def test_no_cf_order(self):
        items = [{'movie':{'id':1}, 'score':50}]
        self.assertEqual(verification_order(items), items)
