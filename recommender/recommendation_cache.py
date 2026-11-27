"""Short-lived recommendation cache keyed by actual preference state."""
import hashlib
import json
import logging
from time import perf_counter
from django.core.cache import cache
from .models import FavoriteMovie, MovieInteraction
from .movie_age_rating import AGE_CACHE_VERSION, ALLOWED_CERTIFICATIONS
from .movie_quality import is_valid_movie

logger = logging.getLogger(__name__)
TIMEOUT = 60


def state_key(user, limit):
    # Read actual rows, including bulk updates and changes from other users.
    favorites = list(FavoriteMovie.objects.filter(tmdb_id__isnull=False)
                     .order_by('user_id', 'tmdb_id').values_list('user_id', 'tmdb_id'))
    history = []
    if not any(uid == user.pk for uid, _ in favorites):
        interactions = MovieInteraction.objects.filter(user=user)
        history = [list(interactions.filter(action='detail').order_by('-created_at', '-pk')
                        .values_list('tmdb_id', flat=True)[:80]),
                   list(interactions.filter(action__in=['favorite', 'unfavorite'])
                        .order_by('-created_at', '-pk').values_list('tmdb_id', 'action'))]
    policy = {k: sorted(v) for k, v in ALLOWED_CERTIFICATIONS.items()}
    payload = [user.pk, limit, favorites, history, AGE_CACHE_VERSION, policy]
    return 'recommendation:v58:' + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def eligible(result):
    # Never extend the lifetime of an age decision or trust a missing decision.
    items = result.get('movies', [])
    if not items:
        return False
    for item in items:
        movie = item['movie']
        if not is_valid_movie(movie) or cache.get(f'movie_age:{AGE_CACHE_VERSION}:{movie["id"]}') != 'allowed':
            return False
    return True


def cached_recommend(user, limit, compute):
    start = perf_counter()
    key = state_key(user, limit)
    result = cache.get(key)
    if isinstance(result, dict) and eligible(result):
        logger.info('V5.8 recommendation_cache HIT seconds=%.4f', perf_counter()-start)
        return result
    result = compute(user, limit)
    if eligible(result) and state_key(user, limit) == key:
        cache.set(key, result, TIMEOUT)
    logger.info('V5.8 recommendation_cache MISS seconds=%.4f', perf_counter()-start)
    return result
