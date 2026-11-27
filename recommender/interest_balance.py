"""Soft diversity: preserve relevance, reduce repeated exposure of an interest."""
from collections import Counter, defaultdict


def balanced_order(items, strength=None, penalty=.65, floor=.55):
    remaining = sorted(items, key=lambda x: (-x['score'], x['movie']['id']))
    counts = Counter()
    strength = strength or {}
    output = []
    while remaining:
        best = remaining[0]['score']
        eligible = [x for x in remaining if x['score'] >= best * floor]
        def priority(x):
            group = x.get('group', ())
            mass = max(.5, strength.get(group, 1.))
            return (x['score'] / (1 + penalty * counts[group] / mass), x['score'], -x['movie']['id'])
        chosen = max(eligible, key=priority)
        remaining.remove(chosen)
        counts[chosen.get('group', ())] += 1
        output.append(chosen)
    return output


def enrichment_order(preliminary, candidates):
    buckets = defaultdict(list)
    for i, (score, group) in enumerate(preliminary):
        buckets[group].append(i)
    for bucket in buckets.values():
        bucket.sort(key=lambda i: (-preliminary[i][0], candidates[i]['id']))
    while buckets:
        for group in sorted(buckets, key=lambda g: (-preliminary[buckets[g][0]][0], g)):
            yield buckets[group].pop(0)
            if not buckets[group]:
                del buckets[group]
