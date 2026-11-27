from django.test import SimpleTestCase
from .robust_evaluation import aggregate,ablations
from .synthetic_dataset import generate_preferences
from .unified_evaluation import evaluate_snapshot

class RobustTests(SimpleTestCase):
    def test_mean_ci(self):
        r=aggregate([dict(scenario='main',algorithm='A',k=5,seed=i,recall=i/10) for i in range(5)])[0]
        self.assertAlmostEqual(r['recall_mean'],.2)
        self.assertGreater(r['recall_ci_high'],.2)
    def test_single_seed(self):
        self.assertIsNone(aggregate([dict(scenario='main',algorithm='A',k=5,seed=42,recall=.2)])[0]['recall_sd'])
    def test_groups_preserve_preferences(self):
        m={i:{'genres':[{'id':i%3}]} for i in range(32)}
        p,g=generate_preferences(m,seed=42,return_groups=True)
        self.assertEqual(p,generate_preferences(m,seed=42));self.assertEqual(set(p),set(g))
    def test_random_empty(self):
        r=evaluate_snapshot({}, {}, random_seed=42)
        self.assertEqual(len(r),27);self.assertTrue(all(x['trials']==0 for x in r))
    def test_paired(self):
        from .unified_evaluation import NAMES
        rows=[dict(scenario='main',seed=42,k=5,algorithm=n,recall=.1 if n=='Adaptive Hybrid' else .2) for n in (*NAMES,'Random-Based')]
        self.assertAlmostEqual(next(r['recall'] for r in ablations(rows) if r['algorithm']=='Adaptive Hybrid + MMR minus Adaptive Hybrid'),.1)
