from unittest import TestCase
from .explanations import explain

class ExplanationTests(TestCase):
    def item(self):
        return {'movie': {'id': 3, 'genres': [{'id': 12, 'name': 'Adventure'}]}, 'group': (1,), 'cb_score': 80., 'cf_boost': 2., 'score': 82., 'support': 2}
    def seeds(self):
        return {1: {'title': 'Fixture 1', 'genre_ids': [12]}}
    def test_favorite(self):
        e = explain(self.item(), 'favorites', self.seeds(), {1: 3})
        self.assertIn('Fixture 1', e['lines'][0]); self.assertIn('Adventure', e['lines'][1])
    def test_history(self):
        e = explain(self.item(), 'history', self.seeds(), {1: .25})
        self.assertIn('xem chi tiết', e['lines'][0])
        self.assertNotIn('phim yêu thích', e['lines'][0])
    def test_no_cf(self):
        item = self.item(); item.update(cf_boost=0, score=80, support=0)
        e = explain(item, 'favorites', self.seeds(), {1: 3})
        self.assertFalse(any('tài khoản' in x for x in e['lines']))
    def test_hybrid(self):
        e = explain(self.item(), 'favorites', self.seeds(), {1: 3})
        self.assertEqual(e['scores'], {'cb': 80., 'boost': 2., 'total': 82.})
        self.assertTrue(any('tài khoản' in x for x in e['lines']))
    def test_cold(self):
        e = explain({'reason': 'Phim phổ biến trên TMDB'}, 'popular', cold=True)
        self.assertIsNone(e['scores']); self.assertIn('Phim phổ biến trên TMDB', e['lines'])
    def test_missing_metadata(self):
        e = explain(self.item(), 'favorites', self.seeds(), {})
        self.assertFalse(any('Fixture 1' in x for x in e['lines']))
    def test_no_mutation(self):
        from copy import deepcopy
        item = self.item(); before = deepcopy(item)
        explain(item, 'favorites', self.seeds(), {1: 3})
        self.assertEqual(item, before)
