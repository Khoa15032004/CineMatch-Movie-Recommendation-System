from unittest.mock import patch
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from .models import FavoriteMovie, MovieInteraction, SearchHistory

MOVIE = {'id': 321, 'title': 'Điện ảnh', 'original_title': 'Cinema', 'poster_path': '/test.jpg', 'overview': 'A story', 'adult': False, 'release_date': '2020-01-01'}

class InteractionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='test602')
        self.client.force_login(self.user)
        self.url = reverse('recommender:tmdb_favorite', args=[321])
        self.headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}

    @patch('recommender.account_views.tmdb.get_movie_details', return_value=MOVIE)
    def test_favorite_desired_state(self, fetch):
        for desired in ('1', '1', '0', '0'):
            response = self.client.post(self.url, {'desired': desired}, **self.headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['is_favorite'], desired == '1')
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(MovieInteraction.objects.filter(user=self.user).count(), 2)
        self.assertFalse(FavoriteMovie.objects.filter(user=self.user).exists())

    def test_favorite_security(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.client.post(self.url, {}, **self.headers).status_code, 400)
        c = Client(enforce_csrf_checks=True); c.force_login(self.user)
        self.assertEqual(c.post(self.url, {'desired':'0'}, **self.headers).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.post(self.url, {'desired':'0'}, **self.headers).status_code, 302)

    @patch('recommender.movie_index.load_movie_index', return_value=[MOVIE])
    @patch('recommender.tmdb_views.tmdb.tmdb_get')
    def test_suggestions_local_no_history(self, api, index):
        url = reverse('recommender:search_suggestions')
        self.assertEqual(self.client.get(url, {'q':'d'}).json()['results'], [])
        results = self.client.get(url, {'q':'dien'}).json()['results']
        self.assertEqual(results[0]['title'], MOVIE['title'])
        self.assertEqual(results[0]['url'], reverse('recommender:tmdb_detail', args=[321]))
        api.assert_not_called()
        self.assertFalse(SearchHistory.objects.filter(user=self.user).exists())

    @patch('recommender.movie_index.load_movie_index', return_value=[])
    @patch('recommender.tmdb_views.tmdb.tmdb_get', return_value={'results':[MOVIE, dict(MOVIE, id=322, adult=True)]})
    def test_suggestions_fallback_filter(self, api, index):
        self.client.logout()
        results = self.client.get(reverse('recommender:search_suggestions'), {'q':'cinema'}).json()['results']
        self.assertEqual(len(results), 1)
        self.assertEqual(api.call_count, 1)
