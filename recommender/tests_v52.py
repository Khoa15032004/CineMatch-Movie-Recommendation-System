from unittest.mock import patch
from django.test import TestCase, SimpleTestCase
from django.contrib.auth import get_user_model
from django.core.cache import cache
from .models import FavoriteMovie, MovieRating, MovieInteraction
from .preference_profile import signal_weights, Profile, build_profile
from .recommendation_engine import recommend


def movie(mid, lang='vi', gid=18):
    return {'id':mid,'title':f'Film {mid}','poster_path':'/test.jpg','overview':'family story','original_language':lang,'genre_ids':[gid],'genres':[{'id':gid,'name':'Drama'}], 'production_countries':[{'iso_3166_1':'VN' if lang=='vi' else 'US'}], 'vote_average':7,'vote_count':100}

class Signals(SimpleTestCase):
    def test_negative_overrides(self):
        p,n=signal_weights({1,2},{1:1,3:5},{1,4})
        self.assertNotIn(1,p); self.assertEqual(n[1],2); self.assertEqual(p[2],3); self.assertEqual(p[3],4.5); self.assertEqual(p[4],.05)
    def test_groups(self):
        p=Profile({1:3,2:3},{3:2},{1,2,3}, {1:movie(1),2:movie(2,'en',28),3:movie(3,'en',28)}).aggregate()
        self.assertEqual(p.languages,{'vi':3,'en':3}); self.assertEqual(p.groups,{('vi',18):3,('en',28):3}); self.assertEqual(p.negative_genres,{28:2})
        self.assertEqual(p.aggregate().languages,{'vi':3,'en':3})

class Integration(TestCase):
    def setUp(self):
        cache.clear(); self.user=get_user_model().objects.create_user(username='v52_test')
    def tearDown(self): cache.clear()
    @patch('recommender.preference_profile.tmdb.get_movie_details',side_effect=lambda mid:movie(mid))
    def test_all_favorites_and_bounded_refresh(self, detail):
        for mid in range(1,71): FavoriteMovie.objects.create(user=self.user,tmdb_id=mid,movie_title=str(mid))
        p=build_profile(self.user); self.assertEqual(len(p.positive),70); self.assertEqual(len(p.excluded),70); self.assertEqual(detail.call_count,12)
        p=build_profile(self.user); self.assertGreaterEqual(len(p.details),24); self.assertEqual(detail.call_count,24)
    @patch('recommender.movie_index.load_movie_index',return_value=[])
    @patch('recommender.recommendation_engine.filter_age_appropriate_movies',side_effect=lambda movies,limit,**kwargs:[m for m in movies if m['id']!=99][:limit])
    @patch('recommender.recommendation_engine.tmdb.popular_movies',return_value=[])
    @patch('recommender.recommendation_engine.tmdb.similar_movies',return_value=[])
    @patch('recommender.recommendation_engine.tmdb.discover_movies',return_value=[])
    @patch('recommender.recommendation_engine.tmdb.discover_similar_candidates',side_effect=lambda **kw:[movie(10),movie(11,'en'),movie(99),movie(1)])
    @patch('recommender.preference_profile.tmdb.get_movie_details',side_effect=lambda mid:movie(mid))
    def test_language_ranking_and_exclusions(self,detail,discover,genres,similar,popular,age,index):
        for mid in range(1,6): FavoriteMovie.objects.create(user=self.user,tmdb_id=mid,movie_title=str(mid))
        result=recommend(self.user); self.assertEqual([r['movie']['id'] for r in result['movies']],[10,11]); self.assertTrue(age.called); self.assertEqual(age.call_args.kwargs["max_checks"],80)
        self.assertTrue(any(c.kwargs.get('original_language')=='vi' for c in discover.call_args_list))
        FavoriteMovie.objects.filter(user=self.user,tmdb_id=1).delete(); self.assertNotIn(1,build_profile(self.user).positive)

    @patch('recommender.preference_profile.tmdb.get_movie_details',side_effect=lambda mid:movie(mid))
    def test_unfavorite_preserves_rating(self, detail):
        MovieInteraction.objects.create(user=self.user,tmdb_id=1,action='detail')
        MovieInteraction.objects.create(user=self.user,tmdb_id=1,action='unfavorite')
        self.assertNotIn(1,build_profile(self.user).positive)
        MovieRating.objects.create(user=self.user,tmdb_id=1,rating=5)
        self.assertEqual(build_profile(self.user).positive[1],4.5)
