from django.test import SimpleTestCase
from . import tmdb_service as tmdb
from .movie_quality import is_valid_movie

class LiveSourceTests(SimpleTestCase):
    def test_popular(self):
        self.assertTrue(any(is_valid_movie(m) for m in tmdb.popular_movies()))
    def test_trending(self):
        self.assertTrue(any(is_valid_movie(m) for m in tmdb.trending_movies()))
