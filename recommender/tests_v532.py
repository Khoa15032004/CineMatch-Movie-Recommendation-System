from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from .models import FavoriteMovie, MovieInteraction

class RemoveFavoriteTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='v532')
        self.client.force_login(self.user)
        self.item = FavoriteMovie.objects.create(user=self.user, tmdb_id=123, movie_title='Example')
        self.url = reverse('recommender:remove_favorite', args=[self.item.pk])
    def test_redirect_and_idempotence(self):
        for _ in range(2):
            self.assertRedirects(self.client.post(self.url), reverse('recommender:favorites'))
        self.assertFalse(FavoriteMovie.objects.filter(pk=self.item.pk).exists())
        self.assertEqual(MovieInteraction.objects.filter(user=self.user, action='unfavorite').count(), 1)
    def test_ajax(self):
        response = self.client.post(self.url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(response.json(), {'ok': True, 'count': 0})
    def test_other_user(self):
        other = get_user_model().objects.create_user(username='other532')
        self.client.force_login(other)
        self.client.post(self.url)
        self.assertTrue(FavoriteMovie.objects.filter(pk=self.item.pk).exists())
    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
