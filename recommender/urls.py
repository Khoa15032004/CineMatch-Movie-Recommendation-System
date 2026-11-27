"""
URL Configuration for Movie Recommendation System
"""
from django.urls import path

from . import views, account_views, tmdb_views, recommendation_views, evaluation_views

app_name = 'recommender'

urlpatterns = [
    path("evaluation/", evaluation_views.evaluation_dashboard, name="evaluation_dashboard"),
    path("for-you/", recommendation_views.for_you, name="for_you"),
    path("api/search-suggestions/", tmdb_views.search_suggestions, name="search_suggestions"),
    path("movies/", tmdb_views.browse, name="tmdb_browse"),
    path("movies/<int:tmdb_id>/", tmdb_views.detail, name="tmdb_detail"),
    path(
        "movies/<int:tmdb_id>/similar/",
        tmdb_views.similar_movies_partial,
        name="tmdb_similar_partial"
    ),
    path('accounts/signup/', account_views.signup, name='signup'),
    path('movies/<int:tmdb_id>/favorite/', account_views.toggle_tmdb_favorite, name='tmdb_favorite'),
    path('interactions/', account_views.interactions, name='interactions'),
    path('favorites/', account_views.favorites, name='favorites'),
    path('favorites/<int:pk>/remove/', account_views.remove_favorite, name='remove_favorite'),
    path('history/', account_views.history, name='history'),
    path('history/clear/', account_views.clear_history, name='clear_history'),
    # Main views
    path('', views.main, name='main'),

    # API endpoints
    path('api/health/', views.health_check, name='health_check'),
]
