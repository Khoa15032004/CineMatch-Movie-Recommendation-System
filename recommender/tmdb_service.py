"""TMDB API integration. API credentials stay server-side."""
import hashlib
import json
from .search_helpers import filter_search_results
from .search_helpers import normalize_search
from .movie_index import INDEX_PATH
from datetime import date
import logging
import requests
from django.conf import settings
from django.core.cache import cache



from .movie_quality import (
    is_valid_movie,
    filter_valid_movies,
)

from .models import Movie
from .search_helpers import (
    search_variants,
    dynamic_search_variants,
    movie_similarity,
    rank_movies,
)

import time
from requests.exceptions import RequestException

from .movie_index import (
    search_movie_index,
    has_confident_index_match,
)

from .search_helpers import parse_search_query, exact_title_match

logger = logging.getLogger(__name__)
BASE_URL = 'https://api.themoviedb.org/3'

class TMDBError(Exception):
    """Safe error displayed when TMDB cannot be reached."""



def tmdb_get(endpoint, params=None, cache_seconds=900):
    """Get TMDB data with cache, limited retry and stale fallback."""
    token = getattr(settings, "TMDB_ACCESS_TOKEN", "")

    if not token:
        raise TMDBError(
            "Chưa cấu hình TMDB_ACCESS_TOKEN. Xem HUONG_DAN_TMDB.md."
        )

    if not endpoint.startswith("/") or endpoint.startswith("//"):
        raise ValueError("Invalid TMDB endpoint")

    parameters = {
        "language": "vi-VN",
        **(params or {}),
    }

    # Keep the existing cache key for compatibility.
    cache_data = json.dumps(
    {"endpoint": endpoint, "params": parameters},
    sort_keys=True,
    ensure_ascii=False,
    default=str,
    )

    cache_key = "tmdb:v2:" + hashlib.sha256(
        cache_data.encode("utf-8")
    ).hexdigest()
    stale_key = cache_key + ":stale"

    use_cache = cache_seconds is not None and cache_seconds > 0

    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    headers = {
        "Authorization": f"Bearer {token}",
        "accept": "application/json",
    }

    max_attempts = 3
    retry_statuses = {429, 500, 502, 503, 504}

    for attempt in range(max_attempts):
        try:
            response = requests.get(
                BASE_URL + endpoint,
                headers=headers,
                params=parameters,
                timeout=(3, 7),
            )

            if response.status_code in (401, 403):
                raise TMDBError(
                    "TMDB từ chối truy cập. "
                    "Vui lòng kiểm tra API Token."
                )

            if response.status_code in retry_statuses:
                if attempt < max_attempts - 1:
                    # Short, bounded retry for temporary failures.
                    delay = 1 if attempt == 0 else 2

                    if response.status_code == 429:
                        retry_after = response.headers.get(
                            "Retry-After"
                        )
                        if retry_after:
                            try:
                                delay = min(
                                    5,
                                    max(1, int(retry_after))
                                )
                            except ValueError:
                                pass

                    time.sleep(delay)
                    continue

                break

            response.raise_for_status()
            data = response.json()

            if use_cache:
                cache.set(cache_key, data, cache_seconds)

                # Retain successful data for temporary outages.
                cache.set(stale_key, data, 86400)

            return data

        except RequestException as exc:
            logger.warning(
                "TMDB request error for %s: %s",
                endpoint,
                type(exc).__name__,
            )

            # Retry only connection/timeout failures.
            if isinstance(
                exc,
                (
                    requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                ),
            ) and attempt < max_attempts - 1:
                time.sleep(1 if attempt == 0 else 2)
                continue

            break

        except ValueError:
            logger.warning(
                "TMDB returned invalid JSON for %s",
                endpoint,
            )
            break

    # Fallback only when caching is enabled.
    if use_cache:
        stale = cache.get(stale_key)
        if stale is not None:
            logger.warning(
                "Using stale TMDB cache for %s",
                endpoint,
            )
            return stale

    raise TMDBError(
        "Không thể tải dữ liệu từ TMDB lúc này. "
        "Vui lòng thử lại sau."
    )






def search_movies_api(movie_name, page=1):
    """Dynamic fuzzy movie search V4."""

    query = str(movie_name or "").strip()

    if not query:
        return []

    variants = dynamic_search_variants(query)

    if not variants:
        return []

    candidates = {}

    
    def collect_movies(keyword):
        params = {
            "query": keyword,
            "page": page,
            "include_adult": "false",
        }

        results = tmdb_get(
            "/search/movie",
            params,
        ).get("results", [])

        results = filter_valid_movies(results)

        for movie in results:
            movie_id = movie.get("id")

            if movie_id is not None:
                candidates[movie_id] = movie

        return results


    # Kiem tra phim trung khop va co do pho bien.
    
    def has_good_match():
        if not candidates:
            return False

        parsed = parse_search_query(query)
        title_query = parsed["title"]

        for movie in candidates.values():

            similarity = movie_similarity(
                title_query,
                movie
            )

            popularity = float(
                movie.get("popularity") or 0
            )

            vote_count = int(
                movie.get("vote_count") or 0
            )

            has_release_date = bool(
                movie.get("release_date")
            )

        # Exact match with supporting metadata
            if similarity == 100:
                if popularity >= 1 or has_release_date:
                    return True

        # High-confidence fuzzy match
            if (
                len(title_query.replace(" ", "")) >= 6
                and similarity >= 93
                and vote_count >= 20
                and has_release_date
            ):
                return True

        return False


    # Giu cach xu ly cac alias cu.
    known_variants = search_variants(query)

    preferred = (
        known_variants[-1]
        if known_variants
        else query
    )

    # Cac trang sau van su dung tim kiem TMDB.
    if page != 1:
        return collect_movies(preferred)

    # Buoc 1: Tim kiem ban dau.
    initial_results = collect_movies(preferred)

    best_similarity = max(
        (
            movie_similarity(query, movie)
            for movie in initial_results
        ),
        default=0,
    )

    # Buoc 2: Tim kiem bo sung neu ket qua chua tot.
    searched = {preferred.casefold()}
    max_api_calls = 4

    if not has_good_match():

        for variant in variants:

            if len(searched) >= max_api_calls:
                break

            if variant.casefold() in searched:
                continue

            searched.add(variant.casefold())

            try:
                results = collect_movies(variant)
            except TMDBError:
                break

            current_best = max(
                (
                    movie_similarity(query, movie)
                    for movie in results
                ),
                default=0,
            )

            best_similarity = max(
                best_similarity,
                current_best,
            )

            # Chi dung khi co phim trung khop
            # va dat nguong pho bien.
            if has_good_match():
                break

    # Buoc 3: Tim kiem trong database noi bo.
    if not has_good_match():

        local_movies = Movie.objects.all().iterator()

        for movie in local_movies:

            if movie.tmdb_id in candidates:
                continue

            movie_data = {
                "id": movie.tmdb_id,
                "title": movie.title,
                "original_title": movie.title,
                "overview": movie.overview,
                "poster_path": movie.poster_path,
                "release_date": (
                    movie.release_date.isoformat()
                    if movie.release_date
                    else ""
                ),
                "vote_average": movie.vote_average,
                "vote_count": movie.vote_count,
                "popularity": 0,
                "genre_ids": [],
            }

            if (
                is_valid_movie(movie_data)
                and movie_similarity(query, movie_data) >= 75   
            ):
                candidates[movie.tmdb_id] = movie_data

    # Buoc 4: Xep hang cac phim ung vien.
    ranked = rank_movies(
        query,
        list(candidates.values()),
        min_similarity=60,
    )

    # Giu ket qua TMDB neu fuzzy khong tim duoc phim.
    if not ranked:
        return initial_results

    return ranked





def popular_movies(page=1):
    results = tmdb_get(
        "/movie/popular",
        {"page": page}
    ).get("results", [])

    return filter_valid_movies(results)


def trending_movies():
    results = tmdb_get(
        "/trending/movie/week"
    ).get("results", [])

    return filter_valid_movies(results)


def discover_movies(genre_id=None, year=None, page=1):

    params = {
        "page": page,
        "sort_by": "popularity.desc",
        "include_adult": "false",
    }

    if genre_id:
        params["with_genres"] = genre_id

    if year:
        params["primary_release_year"] = year

    results = tmdb_get(
        "/discover/movie",
        params
    ).get("results", [])

    return filter_valid_movies(results)


def movie_genres():
    return tmdb_get('/genre/movie/list', cache_seconds=86400).get('genres', [])



def get_movie_details(tmdb_id):
    """Retrieve detailed metadata and certifications."""

    return tmdb_get(
        f"/movie/{int(tmdb_id)}",
        {
            "append_to_response": (
                "keywords,credits,release_dates"
            )
        },
        cache_seconds=3600
    )


def similar_movies(tmdb_id):
    results = tmdb_get(
        f"/movie/{int(tmdb_id)}/similar"
    ).get("results", [])

    return filter_valid_movies(results)


def save_movie_from_tmdb(tmdb_id):
    data = get_movie_details(tmdb_id)
    release_date = data.get('release_date')
    try:
        parsed_date = date.fromisoformat(release_date) if release_date else None
    except ValueError:
        parsed_date = None
    keywords = data.get('keywords', {})
    movie, created = Movie.objects.update_or_create(
        tmdb_id=data['id'],
        defaults={
            'title': data.get('title') or '',
            'overview': data.get('overview') or '',
            'genres': [g['name'] for g in data.get('genres', [])],
            'keywords': [k['name'] for k in keywords.get('keywords', keywords.get('results', []))],
            'release_date': parsed_date,
            'poster_path': data.get('poster_path') or '',
            'vote_average': data.get('vote_average') or 0,
            'vote_count': data.get('vote_count') or 0,
        },
    )
    return movie, created



def search_movies_uncached(movie_name, page=1):
    query = str(movie_name or "").strip()

    if not query:
        return []

    parsed = parse_search_query(query)
    title_query = parsed["title"]

    if not title_query:
        return []

    # 1. Search local index
    index_results = search_movie_index(
        query,
        limit=200,
        min_similarity=65
    )

    # 2. Return confident local results
    if has_confident_index_match(
        query,
        index_results
    ):
        return filter_search_results(
            query,
            index_results
        )

    # 3. Handle literal numeric titles
    if parsed["year"] is not None:
        try:
            literal = tmdb_get(
                "/search/movie",
                {
                    "query": query,
                    "page": 1,
                    "include_adult": "false"
                }
            ).get("results", [])

            exact = [
                movie for movie in literal
                if is_valid_movie(movie)
                and exact_title_match(query, movie)
            ]

            if exact:
                return sorted(
                    exact,
                    key=lambda m: (
                        m.get("vote_count") or 0,
                        m.get("popularity") or 0
                    ),
                    reverse=True
                )

        except TMDBError:
            pass

    # 4. API fallback
    try:
        api_results = search_movies_api(
            title_query,
            page=1
        )

    except TMDBError:
        if not index_results:
            raise

        api_results = []

    # 5. Merge and remove duplicates
    candidates = {}

    for movie in index_results + api_results:
        movie_id = movie.get("id")

        if movie_id is not None:
            candidates[movie_id] = movie

    # 6. Ranking
    ranked = rank_movies(
        query,
        list(candidates.values()),
        min_similarity=65
    )

    # 7. Filtering
    return filter_search_results(
        query,
        ranked
    )



SEARCH_CACHE_VERSION = "v4.5.5-prefix-ranking"

SEARCH_CACHE_TIMEOUT = 600
SEARCH_EMPTY_CACHE_TIMEOUT = 30


def get_search_cache_key(query, page=1):
    try:
        index_version = INDEX_PATH.stat().st_mtime_ns
    except OSError:
        index_version = 0

    payload = {
        "version": SEARCH_CACHE_VERSION,
        "query": normalize_search(query),
        "raw_query": str(query).strip().casefold(),
        "page": page,
        "index_version": index_version,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False
    )

    digest = hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

    return f"movie_search:{digest}"



SEARCH_PAGE_SIZE = 20



def search_movies_all(movie_name):

    query = str(movie_name or "").strip()

    if not normalize_search(query):
        return []

    cache_key = get_search_cache_key(
        query,
        page=1
    )

    cached_results = cache.get(cache_key)

    if cached_results is not None:
        return filter_valid_movies(cached_results)

    results = search_movies_uncached(
        query,
        page=1
    )

    # Quality filtering and deduplication
    # before caching and pagination.
    results = filter_valid_movies(results)

    timeout = (
        SEARCH_CACHE_TIMEOUT
        if results
        else SEARCH_EMPTY_CACHE_TIMEOUT
    )

    cache.set(
        cache_key,
        results,
        timeout=timeout
    )

    return results



def search_movies(movie_name, page=1):
    # Preserve compatibility with existing code
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1

    results = search_movies_all(movie_name)

    start = (page - 1) * SEARCH_PAGE_SIZE
    end = start + SEARCH_PAGE_SIZE

    return results[start:end]


def recommended_movies(tmdb_id, page=1):
    """Retrieve TMDB recommendation candidates."""

    results = tmdb_get(
        f"/movie/{int(tmdb_id)}/recommendations",
        {"page": page}
    ).get("results", [])

    return filter_valid_movies(results)


def discover_similar_candidates(
    genre_ids=None,
    original_language=None,
    page=1
):
    """Retrieve additional content-based candidates."""

    params = {
        "page": page,
        "sort_by": "popularity.desc",
        "include_adult": "false",
    }

    if genre_ids:
        params["with_genres"] = "|".join(
            str(gid) for gid in genre_ids
        )

    if original_language:
        params["with_original_language"] = (
            original_language
        )

    results = tmdb_get(
        "/discover/movie",
        params
    ).get("results", [])

    return filter_valid_movies(results)
