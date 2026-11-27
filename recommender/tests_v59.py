import unittest
from .unified_evaluation import evaluate_snapshot, metrics, NAMES
from .movie_features import extract_features

def movie(mid):
    return dict(id=mid,title=str(mid),overview='family adventure',genre_ids=[12],original_language='en',vote_average=7,vote_count=100)

class UnifiedEvaluationTests(unittest.TestCase):
    def test_metrics(self):
        f={m:extract_features(movie(m)) for m in (1,2)}
        r=metrics([1,2],2,5,f)
        self.assertEqual(r['precision'],.2); self.assertEqual(r['mrr'],.5); self.assertEqual(r['recall'],1)
        self.assertAlmostEqual(r['ndcg'],.6309297535714575)
    def test_empty(self):
        self.assertTrue(all(r['precision'] is None for r in evaluate_snapshot({},{})))
    def test_common_trials(self):
        rows=evaluate_snapshot({1:[1,2,3],2:[1,2,4]}, {m:movie(m) for m in range(1,5)})
        self.assertEqual(len(rows),24); self.assertEqual({r['trials'] for r in rows},{6})
        self.assertEqual({r['algorithm'] for r in rows},set(NAMES))
        self.assertTrue(all(0<=r['catalog_coverage']<=1 for r in rows))
    def test_missing_metadata(self):
        rows=evaluate_snapshot({1:[1,2,3]}, {m:movie(m) for m in (1,2)})
        self.assertEqual(rows[0]['trials'],0)
    def test_no_mutation(self):
        p={1:[1,2,3]}; evaluate_snapshot(p,{m:movie(m) for m in (1,2,3)}); self.assertEqual(p,{1:[1,2,3]})
    def test_invalid_k(self):
        with self.assertRaises(ValueError): evaluate_snapshot({}, {},ks=(0,))
