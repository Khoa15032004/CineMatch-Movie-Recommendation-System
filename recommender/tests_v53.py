import unittest
from .interest_groups import rank_groups, prepare

class InterestTests(unittest.TestCase):
    def test_independent_interests(self):
        a={'genre_ids':[18], 'overview':'family mother home', 'original_language':'vi'}
        b={'genre_ids':[28], 'overview':'hero space battle', 'original_language':'en'}
        c={'genre_ids':[27], 'overview':'ghost haunted', 'original_language':'fr'}
        scores=rank_groups({1:a,2:b},[a,b,c],{1:3,2:3})
        self.assertEqual(scores[0][1],(1,))
        self.assertEqual(scores[1][1],(2,))
        self.assertGreater(min(scores[0][0],scores[1][0]),scores[2][0])
        self.assertEqual(rank_groups({1:a},[b],{1:3})[0][0],0)
    def test_empty(self):
        self.assertEqual(rank_groups({},[{}],{}),[(0.,())])
    def test_similar_group(self):
        a={'genre_ids':[18], 'overview':'family mother home'}
        self.assertEqual(prepare({1:a,2:a},[])[2],[[1,2]])
