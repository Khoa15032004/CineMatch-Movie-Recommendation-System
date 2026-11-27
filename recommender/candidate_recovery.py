"""Bounded second pass; never relax certification rules."""
from .movie_age_rating import filter_age_appropriate_movies

RECOVERY_CHECKS = 40

def recover_candidates(ranked, allowed, statuses, preferred_languages, language, limit, filter_fn=None):
    filter_fn = filter_fn or filter_age_appropriate_movies
    if 'unavailable' in statuses.values():
        return allowed
    preferred = set(preferred_languages)
    remaining = [m for m in ranked if m['id'] not in statuses]
    # Preserve ranking within each partition. Prefer untested relevant languages.
    matching = [m for m in remaining if language(m) in preferred]
    other = [m for m in remaining if language(m) not in preferred]
    if len(allowed) >= limit and (not matching or any(language(m) in preferred for m in allowed)):
        return allowed
    queue = matching + other if len(allowed) < limit else matching
    if not queue:
        return allowed
    extra = filter_fn(queue, limit=limit, max_checks=RECOVERY_CHECKS, diagnostics=statuses)
    seen = {m['id'] for m in allowed}
    return allowed + [m for m in extra if m['id'] not in seen]
