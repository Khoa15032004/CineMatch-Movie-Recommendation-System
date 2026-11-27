
"""Movie Age Rating Filter V5.0.2."""

import logging
AGE_MAX_WORKERS = 4
from django.core.cache import cache
from concurrent.futures import ThreadPoolExecutor
from . import tmdb_service as tmdb
from .movie_quality import is_valid_movie


logger = logging.getLogger(__name__)

AGE_CACHE_VERSION = "v1"

AGE_CACHE_TIMEOUT = 86400 * 7
UNKNOWN_CACHE_TIMEOUT = 3600
ERROR_CACHE_TIMEOUT = 60

MAX_AGE_CHECKS = 24
AGE_MAX_WORKERS = 4

ALLOWED_CERTIFICATIONS = {
    "VN": {"P", "K", "T13"},
    "US": {"G", "PG", "PG-13"},
}


def normalize_certification(value):
    return str(value or "").strip().upper()


def evaluate_certifications(data):
    """Evaluate available regional certifications."""

    if not isinstance(data, dict):
        return False

    certifications = {
        "VN": set(),
        "US": set(),
    }

    for country in data.get("results", []):

        region = country.get("iso_3166_1")

        if region not in certifications:
            continue

        for release in country.get("release_dates", []):

            rating = normalize_certification(
                release.get("certification")
            )

            if rating:
                certifications[region].add(rating)

    found_rating = False

    for region in ("VN", "US"):

        ratings = certifications[region]

        if not ratings:
            continue

        found_rating = True

        # Reject conflicting or unrecognized ratings.
        if not ratings.issubset(
            ALLOWED_CERTIFICATIONS[region]
        ):
            return False

    if found_rating:
        return True

    # Unknown certification is not automatically safe.
    return None


def cache_movie_age_from_details(movie):
    """Reuse certification data from appended metadata."""

    if not isinstance(movie, dict):
        return None

    movie_id = movie.get("id")

    if not movie_id:
        return None

    release_data = movie.get("release_dates")

    if not isinstance(release_data, dict):
        return None

    if not isinstance(release_data.get("results"), list):
        return None

    cache_key = (
        f"movie_age:{AGE_CACHE_VERSION}:{movie_id}"
    )

    cached = cache.get(cache_key)

    if cached in ("allowed", "restricted"):
        return cached

    decision = evaluate_certifications(release_data)

    if decision is True:
        status = "allowed"
        timeout = AGE_CACHE_TIMEOUT

    elif decision is False:
        status = "restricted"
        timeout = AGE_CACHE_TIMEOUT

    else:
        status = "unknown"
        timeout = UNKNOWN_CACHE_TIMEOUT

    cache.set(
        cache_key,
        status,
        timeout=timeout
    )

    return status


def get_movie_age_status(movie_id):
    """Return allowed, restricted, unknown or unavailable."""

    movie_id = int(movie_id)

    cache_key = (
        f"movie_age:{AGE_CACHE_VERSION}:{movie_id}"
    )

    cached = cache.get(cache_key)

    if cached is not None:
        return cached

    try:

        data = tmdb.tmdb_get(
            f"/movie/{movie_id}/release_dates",
            cache_seconds=86400
        )

        decision = evaluate_certifications(data)

        if decision is True:
            status = "allowed"
            timeout = AGE_CACHE_TIMEOUT

        elif decision is False:
            status = "restricted"
            timeout = AGE_CACHE_TIMEOUT

        else:
            status = "unknown"
            timeout = UNKNOWN_CACHE_TIMEOUT

    except tmdb.TMDBError:

        logger.warning(
            "Age rating unavailable for movie %s",
            movie_id
        )

        status = "unavailable"
        timeout = ERROR_CACHE_TIMEOUT

    cache.set(
        cache_key,
        status,
        timeout=timeout
    )

    return status


def is_age_appropriate(movie):

    if not is_valid_movie(movie):
        return False

    return (
        get_movie_age_status(movie["id"])
        == "allowed"
    )



def filter_age_appropriate_movies(
    movies,
    limit=12,
    max_checks=MAX_AGE_CHECKS,
    diagnostics=None
):
    """Concurrent age filtering with stable ranking."""

    if limit <= 0 or max_checks <= 0:
        return []

    candidates = []
    seen = set()

    for movie in movies or []:

        if not is_valid_movie(movie):
            continue

        movie_id = movie["id"]

        if movie_id in seen:
            continue

        seen.add(movie_id)

        cache_movie_age_from_details(movie)

        candidates.append(movie)

        if len(candidates) >= max_checks:
            break

    if not candidates:
        return []

    results = []

    with ThreadPoolExecutor(
        max_workers=AGE_MAX_WORKERS
    ) as executor:

        for start in range(
            0,
            len(candidates),
            AGE_MAX_WORKERS
        ):

            batch = candidates[
                start:start + AGE_MAX_WORKERS
            ]

            statuses = list(
                executor.map(
                    get_movie_age_status,
                    [movie["id"] for movie in batch]
                )
            )

            if diagnostics is not None:
                diagnostics.update({movie["id"]: status for movie, status in zip(batch, statuses)})

            for movie, status in zip(batch, statuses):

                if status == "allowed":
                    results.append(movie)

                if len(results) >= limit:
                    return results

            # Stop requesting more batches during API failure.
            if "unavailable" in statuses:
                break

    return results

