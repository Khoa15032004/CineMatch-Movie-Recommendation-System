
"""Shared movie features for V5.1.2d."""

import re
import unicodedata

from collections import Counter
from math import sqrt


FEATURE_WEIGHTS = {
    "genres": 0.20,
    "overview": 0.30,
    "keywords": 0.20,
    "cast": 0.08,
    "directors": 0.10,
    "language": 0.04,
    "countries": 0.03,
    "collection": 0.05,
}


STOP_WORDS = frozenset("""
    và là của có cho với trong một những các
    được khi này đó thì mà về từ đến đã đang
    sẽ cũng như nhưng vì nên tại theo giữa
    the a an and or of to in on for with
    is are was were be been being
    this that these those it its
    he she they them his her their
    who which what when where how
    from by as at into about
    has have had will would can could
    but not
""".split())


def text_tokens(value):
    """
    Normalize text and extract unigram
    and bigram features.
    """

    text = unicodedata.normalize(
        "NFKC",
        str(value or "")
    ).casefold()

    words = re.findall(
        r"[^\W\d_]+",
        text,
        flags=re.UNICODE
    )

    def meaningful(word):

        return (
            len(word) >= 2
            and word not in STOP_WORDS
        )

    tokens = Counter()

    # Unigram features.
    for word in words:

        if meaningful(word):

            tokens[f"u:{word}"] += 1.0

    # Bigram features.
    for first, second in zip(
        words,
        words[1:]
    ):

        if (
            meaningful(first)
            and meaningful(second)
        ):

            tokens[
                f"b:{first}_{second}"
            ] += 1.5

    return tokens


def extract_features(movie):

    genres = set(
        movie.get("genre_ids") or []
    )

    genres.update(
        item["id"]
        for item in (movie.get("genres") or [])
        if item.get("id") is not None
    )

    raw_keywords = movie.get("keywords") or {}

    keywords = (
        raw_keywords.get(
            "keywords",
            raw_keywords.get("results", [])
        )
        or []
    )

    credits = movie.get("credits") or {}

    collection = (
        movie.get("belongs_to_collection") or {}
    )

    return {

        "genres": genres,

        "overview": text_tokens(
            movie.get("overview")
        ),

        "keywords": {
            item["id"]
            for item in keywords
            if item.get("id") is not None
        },

        "cast": {
            item["id"]
            for item in (
                credits.get("cast") or []
            )[:10]
            if item.get("id") is not None
        },

        "directors": {
            item["id"]
            for item in (
                credits.get("crew") or []
            )
            if item.get("job") == "Director"
            and item.get("id") is not None
        },

        "language": {
            movie["original_language"]
        } if movie.get("original_language") else set(),

        "countries": {
            item["iso_3166_1"]
            for item in (
                movie.get("production_countries") or []
            )
            if item.get("iso_3166_1")
        },

        "collection": {
            collection["id"]
        } if collection.get("id") else set(),
    }


def jaccard_similarity(a, b):

    union = a | b

    if not union:
        return 0.0

    return len(a & b) / len(union)


def cosine_similarity(a, b):

    norm_a = sqrt(
        sum(v * v for v in a.values())
    )

    norm_b = sqrt(
        sum(v * v for v in b.values())
    )

    if not norm_a or not norm_b:

        return 0.0

    dot = sum(
        value * b.get(term, 0)
        for term, value in a.items()
    )

    score = dot / (norm_a * norm_b)

    return max(0.0, min(1.0, score))


def calculate_similarity(source, candidate):
    """
    Adaptive similarity with source-relative
    metadata coverage.

    Missing source features are excluded.
    Missing candidate features contribute zero.
    """

    components = {}

    weighted_sum = 0.0

    source_weight = 0.0

    available_weight = 0.0

    for name, weight in FEATURE_WEIGHTS.items():

        a = source.get(name)

        b = candidate.get(name)

        # Missing source feature:
        # cannot be used for comparison.
        if not a:

            components[name] = None

            continue

        source_weight += weight

        # Missing candidate feature:
        # reduce metadata coverage.
        if not b:

            components[name] = None

            continue

        if name == "overview":

            similarity = cosine_similarity(a, b)

        else:

            similarity = jaccard_similarity(a, b)

        components[name] = similarity

        weighted_sum += weight * similarity

        available_weight += weight

    if not source_weight or not available_weight:

        return 0.0, components

    base_score = weighted_sum / available_weight

    coverage = available_weight / source_weight

    final_score = base_score * coverage

    final_score = max(
        0.0,
        min(1.0, final_score)
    )

    return final_score, components
