"""Rank a bounded popular/trending pool without personal signals."""
from math import log1p
from .movie_quality import is_valid_movie


def rank_cold_start(popular, trending, excluded=()):
    pool = {}
    signals = {}
    excluded = set(excluded)
    blocked = {m.get('id') for m in [*popular, *trending] if isinstance(m, dict) and m.get('adult') is True}
    for source, movies in enumerate((popular, trending)):
        for rank, m in enumerate(movies, 1):
            if not is_valid_movie(m) or m['id'] in excluded or m['id'] in blocked:
                continue
            mid = m['id']
            pool.setdefault(mid, m)
            signals.setdefault(mid, [0., 0.])[source] = max(signals.setdefault(mid, [0., 0.])[source], 1/log1p(rank)*log1p(1))
    items = []
    for mid, movie in pool.items():
        votes = max(0, int(movie.get('vote_count') or 0))
        rating = max(0., min(10., float(movie.get('vote_average') or 0)))
        quality = (votes*rating + 100*6.5)/(votes+100)/10
        p,t = signals[mid]
        score = .4*p + .35*t + .25*quality
        reason = 'Phim phổ biến và đang thịnh hành' if p and t else 'Phim đang thịnh hành trên TMDB' if t else 'Phim phổ biến trên TMDB'
        items.append({'movie': movie, 'score': score*100, 'reason': reason})
    return sorted(items, key=lambda x: (-x['score'], x['movie']['id']))
