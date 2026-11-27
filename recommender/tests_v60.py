from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse

class ReleaseTests(TestCase):
    def test_home(self):
        self.assertRedirects(self.client.get('/'), '/movies/', fetch_redirect_response=False)
    def test_auth_pages(self):
        for url in ('/accounts/login/', '/accounts/signup/'):
            self.assertContains(self.client.get(url), 'CineMatch')
    def test_login(self):
        get_user_model().objects.create_user(username='demo',password='SafeTestPassword123!')
        self.assertRedirects(self.client.post('/accounts/login/',{'username':'demo','password':'SafeTestPassword123!'}),'/',fetch_redirect_response=False)
    def test_signup(self):
        self.assertRedirects(self.client.post('/accounts/signup/',{'username':'newdemo','email':'demo@example.com','password1':'SafeTestPassword123!','password2':'SafeTestPassword123!'}),'/',fetch_redirect_response=False)
    def test_staff_dashboard(self):
        self.assertEqual(self.client.get('/evaluation/').status_code,302)
        user=get_user_model().objects.create_user(username='staff',is_staff=True)
        self.client.force_login(user)
        response=self.client.get('/evaluation/?scenario=dense&k=12&metric=recall')
        self.assertContains(response,'Adaptive Hybrid + MMR')
        self.assertEqual(len(response.context['rows']),9)
        self.assertContains(self.client.get('/admin/dashboard/'),'TMDB')
    def test_csrf(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post('/accounts/login/',{}).status_code,403)
    def test_old_routes_removed(self):
        self.assertEqual(self.client.get('/api/model-status/').status_code,404)
        self.assertEqual(self.client.post('/favorites/toggle/').status_code,404)
