"""V5.2: weighted preferences, bounded metadata refresh and coverage reporting."""
from collections import Counter
from dataclasses import dataclass, field
from .models import FavoriteMovie, MovieInteraction, Movie
from . import tmdb_service as tmdb
from .movie_index import load_movie_index
from django.core.cache import cache

MAX_REFRESH = 12


def signal_weights(favorites, ratings, recent):
    # Legacy argument retained for compatibility; ratings are ignored.
    return ({mid: 3.0 for mid in favorites} if favorites else
            {mid: .25 for mid in recent}), {}


def genre_ids(movie):
    return set(movie.get('genre_ids') or []) | {g['id'] for g in (movie.get('genres') or []) if isinstance(g, dict) and g.get('id') is not None}


def language(movie):
    return str(movie.get('original_language') or '').strip().lower()


def countries(movie):
    return {c['iso_3166_1'] for c in (movie.get('production_countries') or []) if isinstance(c, dict) and c.get('iso_3166_1')}


@dataclass
class Profile:
    positive: dict
    negative: dict
    excluded: set
    details: dict = field(default_factory=dict)
    genres: Counter = field(default_factory=Counter)
    languages: Counter = field(default_factory=Counter)
    countries: Counter = field(default_factory=Counter)
    groups: Counter = field(default_factory=Counter)
    negative_genres: Counter = field(default_factory=Counter)

    def aggregate(self):
        for counter in (self.genres, self.languages, self.countries, self.groups, self.negative_genres):
            counter.clear()
        for mid, weight in self.positive.items():
            movie = self.details.get(mid, {})
            lang = language(movie)
            if lang:
                self.languages[lang] += weight
            for country in countries(movie):
                self.countries[country] += weight
            for gid in genre_ids(movie):
                self.genres[gid] += weight
                if lang:
                    self.groups[(lang, gid)] += weight
        for mid, weight in self.negative.items():
            for gid in genre_ids(self.details.get(mid, {})):
                self.negative_genres[gid] += weight
        return self


def build_profile(user):
    favorites = set(FavoriteMovie.objects.filter(user=user, tmdb_id__isnull=False).values_list('tmdb_id', flat=True))
    ratings = {}
    recent = set(MovieInteraction.objects.filter(user=user, action='detail').values_list('tmdb_id', flat=True)[:80])
    latest = {}
    for mid, action in MovieInteraction.objects.filter(
        user=user, action__in=['favorite', 'unfavorite']
    ).order_by('-created_at', '-pk').values_list('tmdb_id', 'action'):
        latest.setdefault(mid, action)
    recent -= {mid for mid, action in latest.items()
               if action == 'unfavorite' and mid not in favorites}
    positive, negative = signal_weights(favorites, ratings, recent)
    profile = Profile(positive, negative, favorites | set(recent) if not favorites else favorites)
    ids = set(positive) | set(negative)
    local = {m.tmdb_id: m for m in Movie.objects.filter(tmdb_id__in=ids)}
    try:
        names = {g['name']: g['id'] for g in tmdb.movie_genres()} if local else {}
    except (tmdb.TMDBError, TypeError, KeyError):
        names = {}
    index = {m["id"]: m for m in load_movie_index() if m.get("id") in ids}
    missing = []
    for mid in sorted(ids, key=lambda m: (-max(positive.get(m,0), negative.get(m,0)), m)):
        cached = cache.get(f'preference_metadata:v52:{mid}')
        if isinstance(cached, dict) and cached.get('id') == mid:
            profile.details[mid] = cached
            continue
        row = local.get(mid)
        if mid in index:
            profile.details[mid] = index[mid]
        if row:
            profile.details[mid] = {**profile.details.get(mid, {}), 'id': mid, 'overview': row.overview or profile.details.get(mid, {}).get('overview', ''), 'genres': [{'name': g, 'id': names.get(g)} for g in row.genres if isinstance(g,str)], 'keywords': {'keywords': [{'name': k} for k in row.keywords if isinstance(k,str)]}}
        if not cache.get(f'preference_retry:v52:{mid}'):
            missing.append(mid)
    # Rotate naturally as successful metadata enters cache; never fetch every favorite per visit.
    for mid in missing[:MAX_REFRESH]:
        try:
            movie = tmdb.get_movie_details(mid)
            if movie.get('id') == mid:
                profile.details[mid] = movie
                cache.set(f'preference_metadata:v52:{mid}', movie, 86400*7)
        except tmdb.TMDBError:
            cache.set(f'preference_retry:v52:{mid}', True, 60)
            continue
    return profile.aggregate()
