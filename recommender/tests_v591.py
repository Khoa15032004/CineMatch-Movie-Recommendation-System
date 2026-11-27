from unittest import TestCase
from .synthetic_dataset import generate_preferences, describe

class SyntheticTests(TestCase):
    def setUp(self):
        self.metadata={i:{'genres':[{'id':i%5}]} for i in range(1,41)}
    def test_reproducible(self):
        self.assertEqual(generate_preferences(self.metadata),generate_preferences(dict(reversed(list(self.metadata.items())))))
    def test_valid_preferences(self):
        p=generate_preferences(self.metadata)
        self.assertEqual(len(p),50)
        for ids in p.values():
            self.assertTrue(10<=len(ids)<=20)
            self.assertEqual(len(ids),len(set(ids)))
            self.assertTrue(set(ids)<=set(self.metadata))
    def test_invalid(self):
        with self.assertRaises(ValueError): generate_preferences({1:{}})
    def test_summary(self):
        s=describe({1:[1,2,3]},self.metadata,{99:'unknown'})
        self.assertEqual(s['trials'],3)
        self.assertEqual(s['min_candidates'],38)
        self.assertEqual(s['excluded_reasons'],{'unknown':1})
