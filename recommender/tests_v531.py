from unittest import TestCase
from .interest_balance import balanced_order, enrichment_order

class BalanceTests(TestCase):
    def item(self, mid, score, group):
        return {'movie': {'id': mid}, 'score': score, 'group': group}
    def test_diversity(self):
        items = [self.item(i, 60-i, (1,)) for i in range(1, 8)] + [self.item(9, 45, (2,))]
        self.assertIn((2,), [x['group'] for x in balanced_order(items)[:3]])
    def test_relevance_floor(self):
        items = [self.item(i, 60, (1,)) for i in range(1, 8)] + [self.item(9, 5, (2,))]
        self.assertEqual(balanced_order(items)[-1]['movie']['id'], 9)
    def test_no_loss(self):
        items = [self.item(i, 50, (i%2,)) for i in range(10)]
        self.assertCountEqual([x['movie']['id'] for x in balanced_order(items)], list(range(10)))
    def test_enrichment(self):
        scores = [(0.9,(1,)), (.8,(1,)), (.6,(2,))]
        self.assertEqual(list(enrichment_order(scores,[{'id':1},{'id':2},{'id':3}])), [0,2,1])
