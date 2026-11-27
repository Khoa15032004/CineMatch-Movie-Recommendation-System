"""Bounded MMR combined with the existing interest balance."""
from collections import Counter
from .movie_features import extract_features, cosine_similarity, jaccard_similarity


def redundancy(a, b):
    if a['collection'] & b['collection']:
        return 1.0
    weights = {'genres': .25, 'overview': .40, 'keywords': .20, 'cast': .15}
    return sum(w * (cosine_similarity(a[k], b[k]) if k == 'overview' else jaccard_similarity(a[k], b[k])) for k, w in weights.items())


def diversity_order(items, strength=None, limit=12, relevance=.8, penalty=.65, floor=.8):
    remaining = sorted(items, key=lambda x: (-x['score'], x['movie']['id']))
    strength = strength or {}
    counts = Counter()
    features = {x['movie']['id']: extract_features(x['movie']) for x in remaining}
    max_sim = dict.fromkeys(features, 0.)
    output = []
    while remaining and len(output) < limit:
        best = remaining[0]['score']
        eligible = [x for x in remaining if x['score'] >= best * floor]
        def priority(x):
            group = x.get('group', ())
            mass = max(.5, strength.get(group, 1.))
            rel = x['score']/100 / (1 + penalty*counts[group]/mass) if group else x['score']/100
            mid = x['movie']['id']
            return (relevance*rel - (1-relevance)*max_sim[mid], x['score'], -mid)
        chosen = max(eligible, key=priority)
        remaining.remove(chosen)
        output.append(chosen)
        counts[chosen.get('group', ())] += 1
        f = features[chosen['movie']['id']]
        for x in remaining:
            mid = x['movie']['id']
            max_sim[mid] = max(max_sim[mid], redundancy(f, features[mid]))
    return output
