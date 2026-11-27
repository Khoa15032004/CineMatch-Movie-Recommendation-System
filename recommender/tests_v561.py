from contextlib import ExitStack
from time import perf_counter
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.cache import cache
from .models import FavoriteMovie, MovieInteraction
from .recommendation_engine import recommend
from .collaborative_filtering import collaborative_details


def movie(mid):
    return dict(id=mid, title=f'Fixture {mid}', overview='family adventure friendship', poster_path='/test.jpg', original_language='en', genre_ids=[12], genres=[{'id':12,'name':'Adventure'}], vote_average=7, vote_count=200, adult=False)


class VerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.a = get_user_model().objects.create_user(username='verify_a')
        stack = ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch('recommender.tmdb_service.tmdb_get', side_effect=AssertionError('Unexpected network call')))
        for name in ('popular_movies','trending_movies','similar_movies','recommended_movies','discover_movies','discover_similar_candidates'):
            stack.enter_context(patch('recommender.tmdb_service.'+name, return_value=[movie(i) for i in (1,2,3,4,5,6)]))
        stack.enter_context(patch('recommender.tmdb_service.get_movie_details', side_effect=movie))
        stack.enter_context(patch('recommender.movie_index.load_movie_index', return_value=[]))
        stack.enter_context(patch('recommender.movie_age_rating.get_movie_age_status', side_effect=lambda mid: {4:'restricted',5:'unknown'}.get(mid,'allowed')))

    def fav(self,user,*ids):
        for mid in ids: FavoriteMovie.objects.create(user=user,tmdb_id=mid,movie_title=str(mid))

    def run_case(self,mode,excluded=()):
        start=perf_counter(); result=recommend(self.a); elapsed=perf_counter()-start
        ids=[x['movie']['id'] for x in result['movies']]
        print(f'FIXTURE {mode}: {elapsed:.4f}s ids={ids} hybrid={result["hybrid"]}')
        self.assertEqual(result['mode'],mode)
        self.assertTrue(ids); self.assertLessEqual(len(ids),12)
        self.assertEqual(len(ids),len(set(ids)))
        self.assertFalse(set(ids)&(set(excluded)|{4,5}))
        for item in result["movies"]:
            self.assertTrue(item["explanation"]["lines"])
            scores = item["explanation"]["scores"]
            if result["cold_start"]:
                self.assertIsNone(scores)
            else:
                self.assertAlmostEqual(scores["cb"] + scores["boost"], item["score"], delta=.051)
        return result

    def test_cold(self):
        self.assertTrue(self.run_case('popular')['cold_start'])

    def test_history(self):
        MovieInteraction.objects.create(user=self.a,tmdb_id=1,action='detail')
        self.run_case('history',[1])

    def test_single_favorite(self):
        self.fav(self.a,1); self.run_case('favorites',[1])

    def test_hybrid(self):
        self.fav(self.a,1,2)
        for name in ('verify_b','verify_c'):
            self.fav(get_user_model().objects.create_user(username=name),1,2,3)
        self.assertEqual(collaborative_details(self.a.pk)[3]['support'],2)
        result=self.run_case('favorites',[1,2])
        self.assertTrue(result['hybrid'])
        self.assertTrue(any(x['movie']['id']==3 and x['collaborative'] for x in result['movies']))
