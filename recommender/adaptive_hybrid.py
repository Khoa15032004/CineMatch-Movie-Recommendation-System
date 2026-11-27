"""Bounded positive CF boost and verification priority."""
def hybrid_score(cb, cf=None, support=0):
    cb = max(0., min(1., float(cb)))
    if cf is None or support <= 0:
        return cb
    cf = max(0., min(1., float(cf)))
    alpha = .35 + .25 * support / (support + 2)
    return cb + alpha * cf * (1 - cb)


def verification_order(items, max_priority=4):
    strong = [x for x in items if x.get('collaborative') and x.get('support', 0) >= 2]
    strong.sort(key=lambda x: (-x['score'], x['movie']['id']))
    first = strong[:max_priority]
    ids = {x['movie']['id'] for x in first}
    return first + [x for x in items if x['movie']['id'] not in ids]
