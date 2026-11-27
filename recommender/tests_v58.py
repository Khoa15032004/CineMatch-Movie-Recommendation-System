from time import perf_counter
from unittest.mock import Mock
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.cache import cache
from .models import FavoriteMovie, MovieInteraction
from .recommendation_cache import cached_recommend
from .movie_age_rating import AGE_CACHE_VERSION
from .tests_v561 import movie


class CacheTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.a = get_user_model().objects.create_user(username='cache_a')
        self.b = get_user_model().objects.create_user(username='cache_b')
        self.age_key = f'movie_age:{AGE_CACHE_VERSION}:3'
        cache.set(self.age_key, 'allowed', 600)
        self.result = {'movies': [{'movie': movie(3), 'score': 80}], 'mode': 'favorites'}
        self.compute = Mock(return_value=self.result)

    def run_cached(self, user=None, limit=12):
        return cached_recommend(user or self.a, limit, self.compute)

    def favorite(self, user, mid):
        return FavoriteMovie.objects.create(user=user, tmdb_id=mid, movie_title=str(mid))

    def test_hit_and_benchmark(self):
        start = perf_counter(); first = self.run_cached(); cold = perf_counter()-start
        start = perf_counter(); second = self.run_cached(); warm = perf_counter()-start
        self.assertEqual(first, second)
        self.compute.assert_called_once()
        print(f'CACHE FIXTURE mocked_compute miss={cold:.6f}s hit={warm:.6f}s calls=1')

    def test_own_favorite_add_remove(self):
        self.run_cached()
        fav = self.favorite(self.a, 1)
        self.run_cached()
        self.assertEqual(self.compute.call_count, 2)
        # Restoring identical state may safely reuse its prior entry.
        fav.delete()
        self.assertEqual(self.run_cached(), self.result)

    def test_other_user_bulk_change(self):
        self.run_cached()
        FavoriteMovie.objects.bulk_create([FavoriteMovie(user=self.b, tmdb_id=2, movie_title='2')])
        self.run_cached()
        self.assertEqual(self.compute.call_count, 2)

    def test_history_change(self):
        self.run_cached()
        MovieInteraction.objects.create(user=self.a, tmdb_id=1, action='detail')
        self.run_cached()
        self.assertEqual(self.compute.call_count, 2)

    def test_user_and_limit_isolation(self):
        self.run_cached(); self.run_cached(self.b); self.run_cached(limit=5)
        self.assertEqual(self.compute.call_count, 3)

    def test_missing_age_decision(self):
        self.run_cached(); cache.delete(self.age_key); self.run_cached()
        self.assertEqual(self.compute.call_count, 2)

    def test_restricted_age_decision(self):
        self.run_cached(); cache.set(self.age_key, 'restricted', 600)
        self.compute.return_value = {'movies': []}
        self.assertEqual(self.run_cached()['movies'], [])
        self.assertEqual(self.compute.call_count, 2)

    def test_empty_not_cached(self):
        self.compute.return_value = {'movies': []}
        self.run_cached(); self.run_cached()
        self.assertEqual(self.compute.call_count, 2)
