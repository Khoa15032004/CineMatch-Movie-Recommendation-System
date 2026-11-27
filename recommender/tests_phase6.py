"""Offline search regression tests for the index-first search pipeline."""
from unittest.mock import patch
from django.test import SimpleTestCase, override_settings
from .search_helpers import normalize_query, search_variants
from .tmdb_service import search_movies


def movie(mid=2, title='Iron Man'):
    return dict(id=mid, title=title, original_title=title,
                overview='A fictional adventure.', poster_path='/fixture.jpg',
                release_date='2008-05-02', popularity=20, vote_count=100,
                vote_average=7, genre_ids=[28], adult=False)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'v563-search-tests'}})
class Phase6SearchTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)

    def test_normalization(self):
        self.assertEqual(normalize_query('  Người   Nhện  '), 'Người Nhện')

    def test_alias(self):
        self.assertEqual(search_variants('nguoi nhen'), ['nguoi nhen', 'Spider-Man'])

    @patch('recommender.tmdb_service.search_movie_index', return_value=[])
    @patch('recommender.tmdb_service.dynamic_search_variants', return_value=['iron man', 'ironman'])
    @patch('recommender.tmdb_service.tmdb_get')
    def test_fallback_only_when_empty(self, get, variants, index):
        expected = movie()
        get.side_effect = [{'results': []}, {'results': [expected]}]
        self.assertEqual(search_movies('Iron Man'), [expected])
        self.assertEqual(get.call_count, 2)
        self.assertEqual([c.args[1]['query'] for c in get.call_args_list], ['iron man', 'ironman'])
        index.assert_called_once()

    @patch('recommender.tmdb_service.search_movie_index', return_value=[])
    @patch('recommender.tmdb_service.tmdb_get')
    def test_no_extra_call_for_results(self, get, index):
        expected = movie()
        get.return_value = {'results': [expected]}
        self.assertEqual(search_movies('Iron Man'), [expected])
        get.assert_called_once()
        index.assert_called_once()

    @patch('recommender.tmdb_service.search_movie_index')
    @patch('recommender.tmdb_service.tmdb_get')
    def test_empty_query_no_call(self, get, index):
        self.assertEqual(search_movies('  '), [])
        get.assert_not_called()
        index.assert_not_called()

    @patch('recommender.tmdb_service.search_movie_index')
    @patch('recommender.tmdb_service.tmdb_get')
    def test_confident_index_no_api(self, get, index):
        expected = movie()
        index.return_value = [expected]
        self.assertEqual(search_movies('Iron Man'), [expected])
        get.assert_not_called()
        index.assert_called_once()

    @patch('recommender.tmdb_service.search_movie_index', return_value=[])
    @patch('recommender.tmdb_service.tmdb_get')
    def test_cache_reuses_results(self, get, index):
        expected = movie()
        get.return_value = {'results': [expected]}
        self.assertEqual(search_movies('Iron Man'), [expected])
        self.assertEqual(search_movies('Iron Man'), [expected])
        get.assert_called_once()
        index.assert_called_once()
