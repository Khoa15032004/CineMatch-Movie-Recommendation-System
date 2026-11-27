
"""Offline evaluation with multiple leave-one-positive-out trials.

Uses local Movie metadata and FavoriteMovie records only.
Does not call TMDB or modify the database.
"""

from collections import Counter, defaultdict

from .collaborative_filtering import collaborative_scores
from .recommendation_engine import tokens, cosine_scores
from .models import Movie, FavoriteMovie


HYBRID_WEIGHTS = (0.50, 0.65, 0.80)


def _metadata():
    return {
        m.tmdb_id: {
            "id": m.tmdb_id,
            "title": m.title,
            "overview": m.overview or "",
            "genres": [
                {"id": g, "name": str(g)}
                for g in (m.genres or [])
            ],
            "keywords": {
                "keywords": [
                    {"name": str(word)}
                    for word in (m.keywords or [])
                ]
            },
        }
        for m in Movie.objects.all()
    }


def _new_stat():
    return {
        "hits": 0,
        "recommended": 0,
        "users": 0,
        "covered": 0,
    }


def _rank(scores):
    return sorted(scores, key=lambda mid: (-scores[mid], mid))


def evaluate(k=5, min_positive=3):
    if k < 1:
        raise ValueError("k must be >= 1")

    ratings = defaultdict(dict)

    for uid, mid in FavoriteMovie.objects.filter(tmdb_id__gt=0).values_list("user_id", "tmdb_id"):
        ratings[uid][mid] = 1.0

    catalog = set()
    for items in ratings.values():
        catalog.update(items)

    metadata = _metadata()

    positive = {
        uid: sorted(
            mid for mid, score in items.items()
            if score > 0
        )
        for uid, items in ratings.items()
    }

    eligible = {
        uid: mids
        for uid, mids in positive.items()
        if len(mids) >= min_positive
    }

    algorithms = [
        "Content-Based (local)",
        "Collaborative Filtering",
        "Hybrid (local)",
        "Hybrid 50/50",
        "Hybrid 80/20",
    ]

    totals = {name: _new_stat() for name in algorithms}

    for uid, heldout_movies in eligible.items():
        for heldout in heldout_movies:

            # Hide only the target user's current test favorite.
            # Other users retain their own favorites.
            train = {
                other_uid: {
                    mid: score
                    for mid, score in items.items()
                    if not (
                        other_uid == uid and mid == heldout
                    )
                }
                for other_uid, items in ratings.items()
            }

            seen = set(train[uid])
            candidates = sorted(catalog - seen)

            if not candidates:
                continue

            # Collaborative Filtering
            cf, _ = collaborative_scores(
                uid,
                preferences=train,
            )

            cf = {
                mid: score
                for mid, score in cf.items()
                if mid in candidates
            }

            # Content-Based
            seed = Counter()

            for mid, score in train[uid].items():
                if score > 0 and mid in metadata:
                    for term, count in tokens(
                        metadata[mid]
                    ).items():
                        seed[term] += count

            local_candidates = [
                mid for mid in candidates
                if mid in metadata
            ]

            cb = {}

            if seed and local_candidates:
                similarities = cosine_scores(
                    seed,
                    [
                        metadata[mid]
                        for mid in local_candidates
                    ],
                )

                cb = dict(zip(
                    local_candidates,
                    similarities,
                ))

            # Use the same candidate pool for hybrid variants.
            hybrid_candidates = set(cb) | set(cf)

            def hybrid_scores(content_weight):
                cf_weight = 1.0 - content_weight

                return {
                    mid: (
                        content_weight * cb.get(mid, 0.0)
                        + cf_weight * cf.get(mid, 0.0)
                    )
                    for mid in hybrid_candidates
                }

            ranked = {
                "Content-Based (local)": _rank(cb),
                "Collaborative Filtering": _rank(cf),
                "Hybrid (local)": _rank(
                    hybrid_scores(0.65)
                ),
                "Hybrid 50/50": _rank(
                    hybrid_scores(0.50)
                ),
                "Hybrid 80/20": _rank(
                    hybrid_scores(0.80)
                ),
            }

            for name, ordered in ranked.items():
                stat = totals[name]

                stat["users"] += 1

                if ordered:
                    stat["covered"] += 1

                top = ordered[:k]

                stat["recommended"] += len(top)
                stat["hits"] += int(heldout in top)

    results = {}

    for name, stat in totals.items():
        trials = stat["users"]
        hits = stat["hits"]
        recommended = stat["recommended"]

        results[name] = {
            "precision": (
                hits / recommended
                if recommended else None
            ),
            "recall": (
                hits / trials
                if trials else None
            ),
            "hit_rate": (
                hits / trials
                if trials else None
            ),
            "coverage": (
                stat["covered"] / trials
                if trials else None
            ),
            "hits": hits,
            "users": trials,
            "recommendation_trials": stat["covered"],
            "empty_trials": trials - stat["covered"],
            "recommended": recommended,
        }

    return {
        "k": k,
        "eligible_users": len(eligible),
        "favorite_users": len(ratings),
        "catalog_size": len(catalog),
        "metadata_movies": len(metadata),
        "results": results,
        "method": "Favorites leave-one-out (offline)",
        "note": (
            "Mỗi phim yêu thích "
            "được lần lượt giữ lại để kiểm thử. "
            "Các chỉ số được tổng hợp theo lượt kiểm thử, "
            "không phải theo số người dùng riêng biệt. "
            "Content-Based sử dụng metadata SQLite. "
            "Không đo pipeline TMDB trực tuyến."
        ),
    }
