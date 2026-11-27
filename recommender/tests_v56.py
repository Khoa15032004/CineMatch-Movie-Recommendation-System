from unittest import TestCase
from .cold_start import rank_cold_start
from .diversity_ranking import diversity_order


def movie(mid, collection=None, **kw):
    return {'id': mid, 'title': str(mid), 'overview': 'space adventure', 'poster_path': '/a.jpg', 'genre_ids': [12], 'belongs_to_collection': {'id': collection} if collection else None, **kw}


def item(mid, score, collection=None, **kw):
    return {'movie': movie(mid, collection), 'score': score, **kw}


class V56Tests(TestCase):
    def test_cold_dedup(self):
        self.assertEqual(len(rank_cold_start([movie(1)], [movie(1), movie(2)])), 2)
    def test_cold_excluded_invalid(self):
        self.assertEqual(rank_cold_start([movie(1), movie(2, adult=True), movie(3,)], [], {1,3}), [])
    def test_cold_conflicting_adult(self):
        self.assertEqual(rank_cold_start([movie(1)], [movie(1, adult=True)]), [])
    def test_cold_empty(self):
        self.assertEqual(rank_cold_start([], []), [])
    def test_collection_diversity(self):
        rows = [item(1, 80, 10), item(2, 79, 10), item(3, 77, 20)]
        self.assertEqual([x['movie']['id'] for x in diversity_order(rows, limit=2)], [1,3])
    def test_floor(self):
        rows = [item(1, 90, 10), item(2, 85, 10), item(3, 30, 20)]
        self.assertEqual([x['movie']['id'] for x in diversity_order(rows, limit=2)], [1,2])
    def test_preserves_scores(self):
        rows = [item(1, 80), item(2, 79, collaborative=True, support=2)]
        self.assertCountEqual(diversity_order(rows), rows)
    def test_limit_empty(self):
        self.assertEqual(diversity_order([], limit=12), [])
        self.assertEqual(len(diversity_order([item(1,80),item(2,79)], limit=1)),1)
