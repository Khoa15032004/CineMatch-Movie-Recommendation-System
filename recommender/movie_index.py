from .movie_quality import is_valid_movie
import json
from pathlib import Path
from functools import lru_cache

from .search_helpers import (
    normalize_search,
    movie_similarity,
    rank_movies,
    parse_search_query,
)


INDEX_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "movie_title_index.json"
)


@lru_cache(maxsize=1)
def _load_movie_index(modified_time):
    with INDEX_PATH.open(
        "r", encoding="utf-8"
    ) as file:
        return json.load(file)


def load_movie_index():
    if not INDEX_PATH.exists():
        return []

    try:
        return _load_movie_index(
            INDEX_PATH.stat().st_mtime_ns
        )
    except (OSError, ValueError):
        return []


def get_index_size():
    return len(load_movie_index())


def search_movie_index(
    query,
    limit=20,
    min_similarity=65
):
    query = str(query or "").strip()

    if not normalize_search(query):
        return []

    parsed = parse_search_query(query)

    title_query = parsed["title"]
    release_year = parsed["year"]

    movies = load_movie_index()

    if not movies:
        return []

    candidates = []

    for movie in movies:
    
        if not is_valid_movie(movie):
            continue

        if release_year is not None:
            movie_year = str(
                movie.get("release_date") or ""
            )[:4]

            if movie_year != str(release_year):
                continue

        similarity = movie_similarity(
            title_query,
            movie
        )

        if similarity >= min_similarity:
            candidates.append(movie)

    ranked = rank_movies(
        query,
        candidates,
        min_similarity=min_similarity
    )

    return ranked[:limit]




def has_confident_index_match(query, results):
    if not results:
        return False

    from .search_helpers import matches_sequel

    parsed = parse_search_query(query)

    title_query = parsed["title"]
    release_year = parsed["year"]
    sequel_number = parsed["sequel"]

    best_movie = results[0]

    similarity = movie_similarity(
        title_query,
        best_movie
    )

    # Validate release year
    if release_year is not None:
        movie_year = str(
            best_movie.get("release_date") or ""
        )[:4]

        if movie_year != str(release_year):
            return False

    # Validate installment number
    if sequel_number is not None:
        if not matches_sequel(
            best_movie,
            sequel_number
        ):
            return False

        if similarity >= 85:
            return True

    # Short queries require exact matching
    compact_query = title_query.replace(" ", "")

    if len(compact_query) <= 4:
        return similarity == 100

    return similarity >= 90
