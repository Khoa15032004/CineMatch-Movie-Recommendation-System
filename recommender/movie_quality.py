
"""Shared movie quality filter V5.0.1."""

from urllib.parse import urlsplit


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def has_valid_id(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value > 0
    )


def has_valid_poster(value):
    if not has_text(value):
        return False

    path = value.strip()

    return (
        path.startswith("/")
        and not path.startswith("//")
        and len(path) > 1
        and urlsplit(path).path.lower().endswith(
            (".jpg", ".jpeg", ".png", ".webp")
        )
    )


def movie_quality_issues(movie):
    """Return reasons why a movie should be excluded."""

    if not isinstance(movie, dict):
        return ["invalid_data"]

    issues = []

    if not has_valid_id(movie.get("id")):
        issues.append("invalid_id")

    if movie.get("adult") is True:
        issues.append("adult_content")

    if not has_text(movie.get("title")):
        issues.append("missing_title")

    if not has_valid_poster(movie.get("poster_path")):
        issues.append("missing_poster")

    if not has_text(movie.get("overview")):
        issues.append("missing_overview")

    return issues


def is_valid_movie(movie):
    """Check whether a movie has sufficient display data."""

    return not movie_quality_issues(movie)


def filter_valid_movies(movies):
    """Filter invalid movies and remove duplicate TMDB IDs."""

    results = []
    seen = set()

    for movie in movies or []:

        if not is_valid_movie(movie):
            continue

        movie_id = movie["id"]

        if movie_id in seen:
            continue

        seen.add(movie_id)
        results.append(movie)

    return results
