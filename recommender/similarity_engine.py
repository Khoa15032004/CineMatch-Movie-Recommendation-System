
"""Advanced Similar Movie Recommendation V5.1."""

import logging
from math import ceil
from concurrent.futures import ThreadPoolExecutor

from django.core.cache import cache

from . import tmdb_service as tmdb

from .movie_quality import is_valid_movie

from .movie_age_rating import (
    filter_age_appropriate_movies,
    cache_movie_age_from_details
)

from .movie_features import (
    extract_features,
    calculate_similarity
)
from .movie_quality import has_text, has_valid_poster

logger = logging.getLogger(__name__)

SIMILARITY_VERSION = "v5.1.2d"

MAX_CANDIDATES = 80
MAX_ENRICHED = 24
SAME_LANGUAGE_RATIO = 0.0
MAX_WORKERS = 4

MIN_SIMILARITY = 0.20

CACHE_TIMEOUT = 1800


def collect_candidates(source):

    movie_id = source["id"]

    genre_ids = [
        genre["id"]
        for genre in source.get("genres", [])
        if genre.get("id") is not None
    ]

    language = source.get("original_language")

    jobs = [
        lambda: tmdb.similar_movies(movie_id),

        lambda: tmdb.recommended_movies(movie_id),

        lambda: tmdb.discover_similar_candidates(
            genre_ids=genre_ids[:3],
            original_language=language
        ),
    ]

    def fetch(job):

        try:
            return job(), True

        except tmdb.TMDBError:

            logger.warning(
                "Candidate source unavailable for %s",
                movie_id
            )

            return [], False

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        responses = list(
            executor.map(fetch, jobs)
        )

    pool = {}

    for movies, success in responses:

        for movie in movies:

            if not is_valid_movie(movie):
                continue

            candidate_id = movie["id"]

            if candidate_id == movie_id:
                continue

            pool.setdefault(candidate_id, movie)

    complete = all(
        success for _, success in responses
    )

    return list(pool.values())[:MAX_CANDIDATES], complete


def merge_movie_metadata(movie, details):
    """
    Merge candidate metadata without overwriting
    valid fields with empty detail values.
    """

    merged = {**movie, **details}

    # Preserve valid title and overview.
    for field in ("title", "original_title", "overview"):

        if not has_text(details.get(field)):

            if has_text(movie.get(field)):
                merged[field] = movie[field]

    # Preserve a valid poster path.
    if not has_valid_poster(details.get("poster_path")):

        if has_valid_poster(movie.get("poster_path")):
            merged["poster_path"] = movie["poster_path"]

    # Preserve original language when missing.
    if not has_text(details.get("original_language")):

        if has_text(movie.get("original_language")):
            merged["original_language"] = movie[
                "original_language"
            ]

    # Preserve release date when missing.
    if not has_text(details.get("release_date")):

        if has_text(movie.get("release_date")):
            merged["release_date"] = movie["release_date"]

    # Preserve genre IDs if detail metadata is incomplete.
    if not merged.get("genre_ids"):

        merged["genre_ids"] = movie.get(
            "genre_ids", []
        )

    # Never overwrite an adult flag with False.
    if (
        movie.get("adult") is True
        or details.get("adult") is True
    ):
        merged["adult"] = True

    return merged



def enrich_candidate(movie):

    try:

        details = tmdb.get_movie_details(
            movie["id"]
        )

        merged = merge_movie_metadata(
            movie,
            details
        )

        cache_movie_age_from_details(merged)

        return merged, True

    except tmdb.TMDBError:

        logger.warning(
            "Candidate metadata unavailable: %s",
            movie["id"]
        )

        return movie, False



def rank_candidates(source_features, candidates):

    ranked = []

    for movie in candidates:

        if not is_valid_movie(movie):
            continue

        features = extract_features(movie)

        score, components = calculate_similarity(
            source_features,
            features
        )

        ranked.append({
            **movie,
            "similarity_score": round(score * 100, 2),
            "similarity_components": components,
        })

    ranked.sort(
        key=lambda movie: (
            -movie["similarity_score"],
            -(movie.get("vote_count") or 0),
            movie["id"]
        )
    )

    return ranked


def select_shortlist(
    source,
    ranked_candidates,
    limit=MAX_ENRICHED,
    same_language_ratio=SAME_LANGUAGE_RATIO
):
    """
    Reserve part of the shortlist for candidates
    sharing the source movie's original language.

    Remaining positions are filled by similarity rank.
    """

    if limit <= 0:
        return []

    ratio = max(
        0.0,
        min(1.0, float(same_language_ratio))
    )

    source_language = str(
        source.get("original_language") or ""
    ).strip().lower()

    source_id = source.get("id")

    # Remove invalid candidates and duplicates.
    candidates = []
    seen = set()

    for movie in ranked_candidates:

        if not is_valid_movie(movie):
            continue

        movie_id = movie["id"]

        if movie_id == source_id:
            continue

        if movie_id in seen:
            continue

        seen.add(movie_id)
        candidates.append(movie)

    if not source_language or ratio == 0:
        return candidates[:limit]

    # Reserve positions for the original language.
    reserved = ceil(limit * ratio)

    same_language = [
        movie
        for movie in candidates
        if str(
            movie.get("original_language") or ""
        ).strip().lower() == source_language
    ]

    selected = same_language[:reserved]

    selected_ids = {
        movie["id"]
        for movie in selected
    }

    # Fill remaining positions by preliminary rank.
    for movie in candidates:

        if len(selected) >= limit:
            break

        if movie["id"] in selected_ids:
            continue

        selected.append(movie)
        selected_ids.add(movie["id"])

    # Preserve the original preliminary ranking order.
    return [
        movie
        for movie in candidates
        if movie["id"] in selected_ids
    ][:limit]


def recommend_similar(source, limit=12):

    if not source or not source.get("id"):
        return []

    limit = min(max(int(limit), 1), 12)

    movie_id = source["id"]

    cache_key = (
        f"similar_movies:{SIMILARITY_VERSION}:"
        f"{movie_id}:{limit}"
    )

    cached = cache.get(cache_key)

    if cached is not None:

        # Recheck eligibility before returning cached movies.
        return filter_age_appropriate_movies(
            cached,
            limit=limit
        )

    source_features = extract_features(source)

    candidates, sources_complete = collect_candidates(
        source
    )

    if not candidates:
        return []

    # Stage 1: Rank lightweight metadata.
    preliminary = rank_candidates(
        source_features,
        candidates
    )

    shortlist = select_shortlist(
        source,
        preliminary,
        limit=MAX_ENRICHED
    )

    # Stage 2: Fetch detailed metadata concurrently.
    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        enriched_results = list(
            executor.map(
                enrich_candidate,
                shortlist
            )
        )

    enriched = [
        movie for movie, _ in enriched_results
    ]

    metadata_complete = all(
        success for _, success in enriched_results
    )

    # Stage 3: Re-rank using detailed features.
    ranked = rank_candidates(
        source_features,
        enriched
    )

    ranked = [
        movie for movie in ranked
        if movie["similarity_score"]
        >= MIN_SIMILARITY * 100
    ]

    # Stage 4: Quality and age filtering.
    results = filter_age_appropriate_movies(
        ranked,
        limit=limit
    )

    timeout = (
        CACHE_TIMEOUT
        if sources_complete and metadata_complete
        else 60
    )

    # Cache ranked candidates, not the eligibility decision.
    if ranked:
        cache.set(
            cache_key,
            ranked,
            timeout=timeout
        )

    return results
