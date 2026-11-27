from django.test import SimpleTestCase
from unittest.mock import Mock, patch
from .candidate_recovery import recover_candidates, RECOVERY_CHECKS
from .movie_age_rating import evaluate_certifications

class RecoveryTests(SimpleTestCase):
    def test_recovery_prioritizes_unchecked_language(self):
        movies = [dict(id=i, original_language=lang) for i, lang in [(1,'vi'),(2,'en'),(3,'vi'),(4,'en')]]
        f = Mock(return_value=[movies[2]])
        result = recover_candidates(movies, [movies[1]], {1:'unknown',2:'allowed'}, {'vi':3}, lambda m:m['original_language'], 12, f)
        self.assertEqual(result, [movies[1],movies[2]])
        self.assertEqual(f.call_args.args[0], movies[2:])
        self.assertEqual(f.call_args.kwargs['max_checks'], RECOVERY_CHECKS)
    def test_api_failure_stops_recovery(self):
        f = Mock()
        self.assertEqual(recover_candidates([], [], {1:'unavailable'}, {}, lambda m:'vi', 12, f), [])
        f.assert_not_called()
    def test_no_recheck_unknown_or_restricted(self):
        f = Mock()
        recover_candidates([{'id':1},{'id':2}], [], {1:'unknown',2:'restricted'}, {'vi':1}, lambda m:'vi', 12, f)
        f.assert_not_called()
    def test_certification_policy_unchanged(self):
        self.assertIsNone(evaluate_certifications({'results':[]}))
        self.assertFalse(evaluate_certifications({'results':[{'iso_3166_1':'VN','release_dates':[{'certification':'T18'}]}]}))
