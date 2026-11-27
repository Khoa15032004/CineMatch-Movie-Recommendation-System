from django.test import TestCase
from django.contrib.auth import get_user_model
from .models import FavoriteMovie, MovieRating
from .preference_profile import signal_weights
from .collaborative_filtering import collaborative_scores, build_preferences
from .evaluation import evaluate

class FavoritesTests(TestCase):
    def test_profile_signals(self):
        self.assertEqual(signal_weights({1}, {1:1,2:5}, {3}), ({1:3.0}, {}))
        self.assertEqual(signal_weights(set(), {2:5}, {3}), ({3:.25}, {}))
    def test_cf_and_evaluation(self):
        U = get_user_model()
        a = U.objects.create_user(username='a')
        b = U.objects.create_user(username='b')
        for user, ids in [(a,[1,2,4]),(b,[1,2,3])]:
            for mid in ids:
                FavoriteMovie.objects.create(user=user, tmdb_id=mid, movie_title=str(mid))
        MovieRating.objects.create(user=a, tmdb_id=99, rating=5)
        self.assertNotIn(99, build_preferences()[a.pk])
        scores, support = collaborative_scores(a.pk)
        self.assertEqual(set(scores), {3})
        self.assertEqual(support[3], 1)
        self.assertEqual(evaluate()['eligible_users'], 2)
        FavoriteMovie.objects.filter(user=a, tmdb_id=2).delete()
        self.assertEqual(collaborative_scores(a.pk), ({}, {}))

