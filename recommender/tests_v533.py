from unittest.mock import patch
from django.test import SimpleTestCase
from .movie_age_rating import filter_age_appropriate_movies

class AgeDiagnosticsTests(SimpleTestCase):
    def test_diagnostics_preserve_results(self):
        movies = [dict(id=i, title=str(i), overview='Example', poster_path='/x.jpg', adult=False) for i in range(1, 5)]
        statuses = {1:'unknown', 2:'allowed', 3:'restricted', 4:'unavailable'}
        with patch('recommender.movie_age_rating.cache_movie_age_from_details'), patch('recommender.movie_age_rating.get_movie_age_status', side_effect=statuses.__getitem__):
            expected = filter_age_appropriate_movies(movies, limit=2)
            observed = {}
            actual = filter_age_appropriate_movies(movies, limit=2, diagnostics=observed)
        self.assertEqual(actual, expected)
        self.assertEqual([m['id'] for m in actual], [2])
        self.assertEqual(observed, statuses)
