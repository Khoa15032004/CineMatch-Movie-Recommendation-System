from django.test import SimpleTestCase
from django.urls import reverse, NoReverseMatch
from .tmdb_views import imdb_title_url


class IMDbLinkTests(SimpleTestCase):
    def test_valid_ids(self):
        for value in ("tt0848228", "tt123456789"):
            self.assertEqual(imdb_title_url(value), f"https://www.imdb.com/title/{value}/")

    def test_invalid_ids(self):
        for value in (None, "", 123, "tt123", "tt1234567/", "https://example.com", "tt1234567\n"):
            self.assertIsNone(imdb_title_url(value))

    def test_removed_provider_route(self):
        with self.assertRaises(NoReverseMatch):
            reverse("recommender:watch_providers", args=[24428])
