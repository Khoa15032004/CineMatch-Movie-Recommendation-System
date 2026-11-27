"""Independent interest clusters, with shared TF-IDF and bounded metadata scoring."""
from collections import Counter
from math import log
from .movie_features import extract_features, cosine_similarity, jaccard_similarity

WEIGHTS = {'genres': .24, 'overview': .26, 'keywords': .18, 'cast': .06,
           'directors': .06, 'language': .12, 'countries': .03, 'collection': .05}


def features(movie):
    f = extract_features(movie)
    raw = movie.get('keywords') or {}
    if isinstance(raw, dict):
        f['keywords'] = {str(k.get('name') or k.get('id')).casefold() for k in raw.get('keywords', raw.get('results', [])) or [] if k.get('name') or k.get('id')}
    return f


def similarity(a, b, names=None):
    names = names or WEIGHTS
    denom = sum(WEIGHTS[k] for k in names if a[k])
    return sum(WEIGHTS[k] * (cosine_similarity(a[k], b[k]) if k == 'overview' else jaccard_similarity(a[k], b[k])) for k in names if a[k] and b[k]) / denom if denom else 0.


def cluster(seeds, threshold=.34):
    groups = []
    semantic = ('genres', 'overview', 'keywords', 'cast', 'directors', 'collection')
    for mid, f in sorted(seeds.items()):
        scores = [min(min(similarity(f, seeds[x], semantic), similarity(seeds[x], f, semantic)) for x in group) for group in groups]
        if scores and max(scores) >= threshold:
            groups[scores.index(max(scores))].append(mid)
        else:
            groups.append([mid])
    return groups


def prepare(details, candidates):
    seeds = {mid: features(m) for mid, m in details.items() if m}
    docs = [features(m) for m in candidates]
    all_docs = list(seeds.values()) + docs
    df = Counter(t for f in all_docs for t in f['overview'])
    for f in all_docs:
        f['overview'] = {t: (1+log(v))*(1+log((len(all_docs)+1)/(df[t]+1))) for t,v in f['overview'].items()}
    return seeds, docs, cluster(seeds)


def rank_groups(details, candidates, weights):
    seeds, docs, groups = prepare(details, candidates)
    total = sum(weights.get(mid, 0) for mid in seeds) or 1
    results = []
    for doc in docs:
        best = (0., ())
        for group in groups:
            mass = sum(weights.get(mid, 0) for mid in group)
            if not mass:
                continue
            scores = [similarity(seeds[mid], doc) for mid in group]
            score = (.7*max(scores)+.3*sum(s*weights.get(mid,0) for s,mid in zip(scores,group))/mass)*(.85+.15*mass/total)
            if score > best[0]:
                best = (score, tuple(group))
        results.append(best)
    return results
