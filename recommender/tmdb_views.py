
"""Public TMDB browse pages."""

from datetime import date
from urllib.parse import urlencode
import re

from django.core.paginator import Paginator
from django.shortcuts import render
from django.views.decorators.http import require_GET
from .similarity_engine import recommend_similar
from . import tmdb_service as tmdb
from .movie_quality import filter_valid_movies

from .models import (
    SearchHistory,
    FavoriteMovie,
    MovieInteraction,
)


def _page(value):
    try:
        return min(max(int(value), 1), 500)
    except (TypeError, ValueError):
        return 1


@require_GET
def browse(request):

    query = request.GET.get("q", "").strip()[:120]
    genre = request.GET.get("genre", "").strip()
    year = request.GET.get("year", "").strip()

    page = _page(request.GET.get("page"))

    genre = (
        genre
        if genre.isdigit() and len(genre) <= 8
        else ""
    )

    year = (
        year
        if (
            year.isdigit()
            and len(year) == 4
            and 1900 <= int(year) <= date.today().year + 3
        )
        else ""
    )

    context = {
        "query": query,
        "selected_genre": genre,
        "year": year,
        "page": page,
        "movies": [],
        "genres": [],
        "error": None,
        "mode": "popular",
        "has_next": False,
        "has_previous": False,
    }

    try:
        context["genres"] = tmdb.movie_genres()

        # ==========================================
        # 1. SEARCH MODE
        # ==========================================

        if query:

            context["mode"] = "search"

            results = tmdb.search_movies_all(query)

            paginator = Paginator(
                results,
                tmdb.SEARCH_PAGE_SIZE
            )

            page_obj = paginator.get_page(page)

            context.update({
                "movies": list(page_obj.object_list),
                "page": page_obj.number,
                "page_obj": page_obj,
                "total_results": paginator.count,
                "total_pages": paginator.num_pages,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous(),
                "page_range": list(
                    paginator.get_elided_page_range(
                        page_obj.number,
                        on_each_side=2,
                        on_ends=1
                    )
                ),
                "page_ellipsis": paginator.ELLIPSIS,
            })

            if request.user.is_authenticated and page == 1:
                SearchHistory.objects.create(
                    user=request.user,
                    query=query
                )

        # ==========================================
        # 2. DISCOVER / POPULAR MODE
        # ==========================================

        else:

            if genre or year:

                context["mode"] = "discover"

                params = {
                    "page": page,
                    "sort_by": "popularity.desc",
                    "include_adult": "false",
                }

                if genre:
                    params["with_genres"] = genre

                if year:
                    params["primary_release_year"] = year

                data = tmdb.tmdb_get(
                    "/discover/movie",
                    params
                )

            else:

                data = tmdb.tmdb_get(
                    "/movie/popular",
                    {"page": page}
                )

                if page == 1:
                    context["trending"] = (
                        tmdb.trending_movies()[:8]
                    )

            total_pages = min(
                int(data.get("total_pages") or 0),
                500
            )

            # Movie Quality Filter V5.0.1
            valid_movies = filter_valid_movies(
                data.get("results", [])
            )

            context.update({
                "movies": valid_movies,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1,
            })

    except tmdb.TMDBError as exc:
        context["error"] = str(exc)

    return render(
        request,
        "recommender/tmdb_browse.html",
        context
    )


def imdb_title_url(imdb_id):
    """Build a title URL only from a valid IMDb identifier."""
    if isinstance(imdb_id, str) and re.fullmatch(r"tt[0-9]{7,}", imdb_id):
        return f"https://www.imdb.com/title/{imdb_id}/"
    return None


@require_GET
def detail(request, tmdb_id):

    context = {
        "movie": None,
        "similar": [],
        "error": None
    }

    try:
        context["movie"] = tmdb.get_movie_details(
            tmdb_id
        )

        

    except tmdb.TMDBError as exc:
        context["error"] = str(exc)

    if context["movie"]:
        movie = context["movie"]
        title = movie.get("title") or ""
        original = movie.get("original_title") or title
        year = (movie.get("release_date") or "")[:4]
        context["google_url"] = "https://www.google.com/search?" + urlencode({"q": f"{title} {original} {year} phim"})
        context["imdb_url"] = imdb_title_url(movie.get("imdb_id"))
    if context["movie"] and request.user.is_authenticated:

        context["is_favorite"] = (
            FavoriteMovie.objects.filter(
                user=request.user,
                tmdb_id=tmdb_id
            ).exists()
        )


        MovieInteraction.objects.create(
            user=request.user,
            tmdb_id=tmdb_id,
            action="detail"
        )

    return render(
        request,
        "recommender/tmdb_detail.html",
        context
    )


@require_GET
def similar_movies_partial(request, tmdb_id):
    """Load similar movies independently of the detail page."""

    context = {
        "similar": [],
        "error": None,
    }

    status = 200

    try:

        source = tmdb.get_movie_details(tmdb_id)

        context["similar"] = recommend_similar(
            source,
            limit=12
        )

    except tmdb.TMDBError:

        context["error"] = (
            "Không thể tải phim tương tự. "
            "Vui lòng thử lại sau."
        )

        status = 503

    return render(
        request,
        "recommender/tmdb_similar_partial.html",
        context,
        status=status
    )



@require_GET
def search_suggestions(request):
    """Read-only autocomplete: never records search history."""
    from django.http import JsonResponse
    from django.urls import reverse
    from .movie_index import load_movie_index
    from .search_helpers import normalize_search
    query = request.GET.get('q', '').strip()[:120]
    normalized = normalize_search(query)
    if len(normalized) < 2:
        return JsonResponse({'results': []})
    matches = []
    for movie in filter_valid_movies(load_movie_index()):
        titles = [normalize_search(movie.get(key)) for key in ('title', 'original_title')]
        ranks = [0 if t.startswith(normalized) else 1 if normalized in t else 2 for t in titles]
        rank = min(ranks)
        if rank < 2:
            matches.append((rank, movie))
    matches.sort(key=lambda pair: pair[0])
    movies = [movie for _, movie in matches[:6]]
    if not movies and len(normalized) >= 3:
        try:
            movies = filter_valid_movies(tmdb.tmdb_get('/search/movie', {
                'query': query, 'page': 1, 'include_adult': 'false',
            }).get('results', []))[:6]
        except tmdb.TMDBError:
            pass
    return JsonResponse({'results': [dict(
        title=m['title'], year=(m.get('release_date') or '')[:4],
        poster='https://image.tmdb.org/t/p/w92' + m['poster_path'],
        url=reverse('recommender:tmdb_detail', args=[m['id']]),
    ) for m in movies]})
