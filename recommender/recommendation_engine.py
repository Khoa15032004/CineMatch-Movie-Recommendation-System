"""Personalized TMDB recommendations: TF-IDF cosine + genre preference + quality.
No training dataset required. Candidate retrieval and detailed metadata are cached by tmdb_service.
"""
from .movie_age_rating import filter_age_appropriate_movies
from .movie_quality import is_valid_movie
from .candidate_recovery import recover_candidates
from .adaptive_hybrid import hybrid_score, verification_order
from .cold_start import rank_cold_start
from .diversity_ranking import diversity_order
from .explanations import explain
from collections import Counter, defaultdict
from math import log, sqrt
import re
import logging
from time import perf_counter
from django.core.cache import cache

logger = logging.getLogger(__name__)
MAX_PERSONAL_AGE_CHECKS = 80
MAX_CANDIDATE_REFRESH = 24
MAX_GROUP_QUERIES = 24
from . import tmdb_service as tmdb
from .collaborative_filtering import collaborative_scores


def tokens(movie):
    """Language-agnostic tokenization, weighted for genres and keywords."""
    genres = [g.get('name', '') for g in movie.get('genres', [])]
    raw_keywords = movie.get('keywords') or {}
    keywords = raw_keywords.get('keywords', raw_keywords.get('results', [])) if isinstance(raw_keywords, dict) else []
    terms = []
    for value, repeat in [(genres, 4), ([k.get('name', '') for k in keywords], 3), ([movie.get('overview') or ''], 1)]:
        for v in value:
            terms.extend(re.findall(r'\w+', v.lower(), flags=re.UNICODE) * repeat)
    return Counter(t for t in terms if len(t) > 2)


def cosine_scores(profile, candidates):
    """TF-IDF cosine similarity with IDF calculated from this candidate pool."""
    docs = [profile] + [tokens(m) for m in candidates]
    df = Counter()
    for doc in docs:
        df.update(doc.keys())
    n = len(docs)
    def vector(doc):
        return {t: (1 + log(count)) * (log((n + 1) / (df[t] + 1)) + 1) for t, count in doc.items() if count > 0}
    a = vector(profile)
    norm_a = sqrt(sum(x*x for x in a.values()))
    scores = []
    for doc in docs[1:]:
        b = vector(doc)
        denom = norm_a * sqrt(sum(x*x for x in b.values()))
        scores.append(sum(value * b.get(term, 0) for term, value in a.items()) / denom if denom else 0)
    return scores


def recommend(user, limit=12):
    from .recommendation_cache import cached_recommend
    limit = max(1, min(int(limit), 12))
    return cached_recommend(user, limit, recommend_uncached)


def recommend_uncached(user, limit=12):
    from .preference_profile import build_profile, genre_ids, language, countries
    from .movie_index import load_movie_index
    limit = max(1, min(int(limit), 12))
    from .models import FavoriteMovie
    started = perf_counter()
    prefs = build_profile(user)
    favorites = set(FavoriteMovie.objects.filter(user=user, tmdb_id__isnull=False).values_list("tmdb_id", flat=True))
    prefs.excluded.update(favorites)
    mode = "favorites" if favorites else "history" if prefs.positive else "popular"
    cf_scores, cf_support = collaborative_scores(user.pk)
    logger.info("V5.4 cf candidates=%s max_score=%.4f max_support=%s", len(cf_scores), max(cf_scores.values(), default=0.0), max(cf_support.values(), default=0))
    if not prefs.positive:
        sources = []
        for fn in (tmdb.popular_movies, tmdb.trending_movies):
            try:
                sources.append(fn())
            except tmdb.TMDBError:
                sources.append([])
                logger.warning('V5.6 cold_start source_failed=%s', getattr(fn, "__name__", type(fn).__name__))
        ranked = rank_cold_start(*sources, excluded=prefs.excluded)
        allowed = filter_age_appropriate_movies([x['movie'] for x in ranked], limit=limit*2, max_checks=40)
        allowed_ids = {m['id'] for m in allowed}
        excluded = prefs.excluded | set(FavoriteMovie.objects.filter(user=user, tmdb_id__isnull=False).values_list('tmdb_id', flat=True))
        selected = diversity_order([x for x in ranked if x['movie']['id'] in allowed_ids and x['movie']['id'] not in excluded], limit=limit)
        logger.info('V5.6 cold_start pool=%s allowed=%s selected=%s seconds=%.3f', len(ranked), len(allowed), len(selected), perf_counter()-started)
        return {'movies': [{**x, 'score': None, 'explanation': explain(x, mode, cold=True)} for x in selected], 'cold_start': True, 'hybrid': False, 'mode': mode}
    from .interest_groups import features, cluster, rank_groups
    from .interest_balance import balanced_order, enrichment_order
    groups = cluster({mid: features(m) for mid, m in prefs.details.items() if mid in prefs.positive and m})
    pool = {}
    retrieval_stats = Counter()
    logger.info("V5.3.3 profile mode=%s signals=%s metadata=%s languages=%s", mode, len(prefs.positive), len(prefs.details), dict(prefs.languages))
    def add(items):
        for movie in items:
            lang = language(movie) or 'unknown'
            retrieval_stats[(lang, 'received')] += 1
            if not is_valid_movie(movie):
                retrieval_stats[(lang, 'invalid')] += 1
            elif movie['id'] in prefs.excluded:
                retrieval_stats[(lang, 'excluded')] += 1
            if is_valid_movie(movie) and movie['id'] not in prefs.excluded:
                mid = movie['id']
                if mid not in pool:
                    pool[mid] = movie
                else:
                    pool[mid] = {**movie, **pool[mid]}
                    if movie.get("adult") is True:
                        pool[mid]["adult"] = True
    def fetch(fn, *args, **kwargs):
        try:
            add(fn(*args, **kwargs))
        except tmdb.TMDBError:
            retrieval_stats[("unknown", "api_error")] += 1
    # Round-robin retrieval across interests, with a global request budget.
    groups = sorted(groups, key=lambda g: (-sum(prefs.positive[m] for m in g), g[0]))
    queues = []
    for group in groups:
        langs, genres, pairs = Counter(), Counter(), Counter()
        for mid in group:
            movie = prefs.details[mid]
            lang = language(movie)
            for gid in genre_ids(movie):
                genres[gid] += prefs.positive[mid]
                if lang:
                    pairs[(lang, gid)] += prefs.positive[mid]
            if lang:
                langs[lang] += prefs.positive[mid]
        representative = group[0]
        jobs = [(tmdb.similar_movies, (representative,), {})]
        if pairs:
            lang, gid = pairs.most_common(1)[0][0]
            jobs.append((tmdb.discover_similar_candidates, (), {'genre_ids':[gid], 'original_language':lang, 'page':2}))
        jobs.append((tmdb.recommended_movies, (representative,), {}))
        for (lang, gid), _ in pairs.most_common(2):
            jobs.append((tmdb.discover_similar_candidates, (), {'genre_ids':[gid], 'original_language':lang}))
        for lang, _ in langs.most_common(1):
            jobs.append((tmdb.discover_similar_candidates, (), {'original_language':lang, 'page':2}))
        for mid in group[1:]:
            jobs.append((tmdb.similar_movies, (mid,), {}))
        queues.append((tuple(group), jobs))
    queries = 0
    while queues and queries < MAX_GROUP_QUERIES:
        for group, jobs in list(queues):
            if queries >= MAX_GROUP_QUERIES:
                break
            fn, args, kwargs = jobs.pop(0)
            before = len(pool)
            fetch(fn, *args, **kwargs)
            logger.info('V5.3.1 retrieval group=%s source=%s new=%s', group, getattr(fn, "__name__", type(fn).__name__), len(pool)-before)
            queries += 1
            if not jobs:
                queues.remove((group, jobs))
    if not groups:
        for gid, _ in prefs.genres.most_common(3):
            fetch(tmdb.discover_movies, genre_id=gid)
    cf_priority = sorted(cf_scores, key=lambda mid: (-cf_scores[mid], mid))[:8]
    for mid in cf_priority:
        if mid in prefs.excluded:
            continue
        try:
            full = tmdb.get_movie_details(mid)
            if isinstance(full, dict) and full.get('id') == mid:
                if full.get('adult') is True:
                    prefs.excluded.add(mid)
                    pool.pop(mid, None)
                else:
                    merged = {**pool.get(mid, {}), **{k:v for k,v in full.items() if v is not None and v != '' and v != []}}
                    if pool.get(mid, {}).get('adult') is True:
                        merged['adult'] = True
                    add([merged])
                    if is_valid_movie(merged):
                        pool[mid] = merged
                        cache.set(f'preference_metadata:v52:{mid}', full, 86400*7)
            logger.info('V5.5 cf_metadata id=%s in_pool=%s', mid, mid in pool)
        except tmdb.TMDBError:
            logger.info('V5.5 cf_metadata id=%s api_error=True in_pool=%s', mid, mid in pool)
    fetch(tmdb.popular_movies)
    # Index has no language field in the current version; never infer it from title.
    index = [m for m in load_movie_index() if is_valid_movie(m) and m['id'] not in prefs.excluded and genre_ids(m) & prefs.genres.keys()]
    index.sort(key=lambda m: (-sum(prefs.genres[g] for g in genre_ids(m)), -float(m.get('vote_count') or 0), m['id']))
    add(index[:40])
    # Resolve missing language from authoritative metadata, never title guesses.
    refreshed = 0
    for mid, movie in list(pool.items()):
        if language(movie):
            continue
        details = cache.get(f'preference_metadata:v52:{mid}')
        if not isinstance(details, dict) or details.get('id') != mid:
            if refreshed >= 6 or cache.get(f'candidate_retry:v521:{mid}'):
                continue
            refreshed += 1
            try:
                details = tmdb.get_movie_details(mid)
            except tmdb.TMDBError:
                cache.set(f'candidate_retry:v521:{mid}', True, 60)
                break
            if not isinstance(details, dict) or details.get('id') != mid:
                continue
            cache.set(f'preference_metadata:v52:{mid}', details, 86400*7)
        if details.get('adult') is True:
            pool.pop(mid, None)
            continue
        merged = {**movie, **{k: v for k, v in details.items() if v is not None and v != '' and v != []}}
        if is_valid_movie(merged):
            pool[mid] = merged
    logger.info("V5.3.3 retrieval=%s pool=%s", dict(retrieval_stats), dict(Counter(language(m) or "unknown" for m in pool.values())))
    candidates = list(pool.values())
    if not candidates:
        logger.info('V5.3.3 mode=%s seconds=%.3f empty_pool=True', mode, perf_counter()-started)
        return {'movies': [], 'cold_start': False, 'hybrid': False, 'mode': mode}
    # Enrich only the strongest preliminary candidates, using the existing cache.
    details = {mid: m for mid, m in prefs.details.items() if mid in prefs.positive}
    preliminary = rank_groups(details, candidates, prefs.positive)
    for i in list(enrichment_order(preliminary, candidates))[:24]:
        movie = candidates[i]
        mid = movie['id']
        full = cache.get(f'preference_metadata:v52:{mid}')
        if not isinstance(full, dict) or full.get('id') != mid:
            if refreshed >= MAX_CANDIDATE_REFRESH or cache.get(f'candidate_retry:v521:{mid}'):
                continue
            refreshed += 1
            try:
                full = tmdb.get_movie_details(mid)
            except tmdb.TMDBError:
                cache.set(f'candidate_retry:v521:{mid}', True, 60)
                break
            if not isinstance(full, dict) or full.get('id') != mid:
                continue
            cache.set(f'preference_metadata:v52:{mid}', full, 86400*7)
        if full.get('adult') is True:
            candidates[i] = {**movie, 'adult': True}
        else:
            candidates[i] = {**movie, **{k:v for k,v in full.items() if v is not None and v != '' and v != []}}
    candidates = [m for m in candidates if is_valid_movie(m)]
    content = rank_groups(details, candidates, prefs.positive)
    result = []
    language_mass = sum(prefs.languages.values()) or 1
    for movie, (sim, group) in zip(candidates, content):
        quality = max(0., min(float(movie.get('vote_average') or 0)/10, 1.)) * min(1., log(1+max(0,int(movie.get('vote_count') or 0)))/log(1001))
        score = .82*sim + .10*quality + .08*prefs.languages.get(language(movie), 0)/language_mass
        cf = cf_scores.get(movie['id'])
        cb_score = score
        score = hybrid_score(score, cf, cf_support.get(movie['id'], 0))
        score = max(0., min(1., score))
        reason = 'Người dùng có sở thích tương tự cũng yêu thích' if cf is not None else 'Phù hợp một nhóm phim bạn yêu thích' if group else 'Gợi ý khám phá thêm'
        result.append({'movie': movie, 'score': round(score*100,1), 'reason': reason, 'collaborative': cf is not None, 'support': cf_support.get(movie['id'],0), 'group': group, 'cb_score': round(cb_score*100, 3), 'cf_boost': round((score-cb_score)*100, 3)})
    result.sort(key=lambda item: (-item['score'], item['movie']['id']))
    # Diversify before age checks, then again among verified eligible movies.
    strength = {tuple(g): max(.5, len(g)**.5) for g in groups}
    ranked_items = balanced_order([x for x in result if language(x['movie'])], strength)
    ranked = [x['movie'] for x in verification_order(ranked_items)]
    age_statuses = {}
    age_started = perf_counter()
    allowed = filter_age_appropriate_movies(ranked, limit=min(limit*2, MAX_PERSONAL_AGE_CHECKS), max_checks=MAX_PERSONAL_AGE_CHECKS, diagnostics=age_statuses)
    initial_count = len(allowed)
    initial_checked = len(age_statuses)
    allowed = recover_candidates(ranked, allowed, age_statuses, prefs.languages, language, limit, filter_fn=filter_age_appropriate_movies)
    logger.info("V5.3.4 recovery initial_checked=%s extra_checked=%s initial_allowed=%s recovered=%s", initial_checked, len(age_statuses)-initial_checked, initial_count, len(allowed)-initial_count)
    logger.info("V5.3.3 age_by_language=%s age_seconds=%.3f unknown_language=%s", dict(Counter((language(m), age_statuses.get(m["id"], "not_checked")) for m in ranked)), perf_counter()-age_started, sum(not language(m) for m in candidates))
    allowed_ids = {m['id'] for m in allowed}
    # Re-read favorites before returning, including changes during API requests.
    excluded = prefs.excluded | set(FavoriteMovie.objects.filter(user=user, tmdb_id__isnull=False).values_list('tmdb_id', flat=True))
    eligible = [x for x in ranked_items if x['movie']['id'] in allowed_ids and x['movie']['id'] not in excluded]
    baseline = balanced_order(eligible, strength)[:limit]
    safe = diversity_order(eligible, strength, limit=limit)
    logger.info('V5.6 diversity eligible=%s baseline=%s selected=%s cf_before=%s cf_after=%s', len(eligible), [x['movie']['id'] for x in baseline], [x['movie']['id'] for x in safe], sum(x['collaborative'] for x in baseline), sum(x['collaborative'] for x in safe))
    logger.info('V5.3.2 mode=%s seconds=%.3f pool_languages=%s eligible_languages=%s', mode, perf_counter()-started, dict(Counter(language(m) or 'unknown' for m in candidates)), dict(Counter(language(m) for m in allowed)))
    logger.info('V5.3.1 groups=%s candidates=%s known_language=%s refresh=%s allowed=%s selected=%s languages=%s',
                groups, dict(Counter(x['group'] for x in result)), len(ranked), refreshed,
                dict(Counter(x['group'] for x in ranked_items if x['movie']['id'] in allowed_ids)),
                dict(Counter(x['group'] for x in safe)), dict(Counter(language(x['movie']) for x in safe)))
    by_id = {x['movie']['id']: x for x in result}
    ranks = {x['movie']['id']: i for i, x in enumerate(ranked_items, 1)}
    selected_ids = {x['movie']['id'] for x in safe}
    for mid in cf_priority:
        item = by_id.get(mid, {})
        logger.info('V5.5 cf_candidate id=%s in_pool=%s cb_score=%s cf_score=%.4f support=%s hybrid_score=%s rank_before_age=%s age_status=%s eligible=%s selected=%s', mid, mid in pool, item.get('cb_score'), cf_scores[mid], cf_support.get(mid, 0), item.get('score'), ranks.get(mid), age_statuses.get(mid, 'not_checked'), mid in allowed_ids, mid in selected_ids)
    for item in safe:
        item['explanation'] = explain(item, mode, prefs.details, prefs.positive)
    return {'movies': safe, 'cold_start': False, 'hybrid': any(item['collaborative'] for item in safe), 'mode': mode}
