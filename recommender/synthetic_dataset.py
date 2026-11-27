"""Reproducible synthetic favorites; no ORM or database writes."""
from random import Random
from collections import Counter


def generate_preferences(metadata, users=50, minimum=10, maximum=20, seed=42, return_groups=False):
    ids=sorted(metadata)
    if not 1 <= users or not 3 <= minimum <= maximum <= len(ids):
        raise ValueError('Invalid users or favorite counts for catalog')
    rng=Random(seed)
    genres={m:{g['id'] for g in metadata[m].get('genres',[]) if isinstance(g,dict) and 'id' in g} for m in ids}
    pool=sorted(set().union(*genres.values()))
    prefs={}; groups={}
    for u in range(1,users+1):
        interests=set(rng.sample(pool,min(len(pool),rng.randint(1,3))))
        affinity=rng.choice([0.,1.,3.])
        groups[u]={0.:"random",1.:"moderate",3.:"strong"}[affinity]
        remaining=ids.copy(); chosen=[]
        for _ in range(rng.randint(minimum,maximum)):
            weights=[1+affinity*len(genres[m]&interests) for m in remaining]
            m=rng.choices(remaining,weights=weights,k=1)[0]
            chosen.append(m); remaining.remove(m)
        prefs[u]=sorted(chosen)
    return (prefs,groups) if return_groups else prefs


def describe(preferences, metadata, excluded):
    counts=[len(set(v)&set(metadata)) for v in preferences.values()]
    return dict(users=len(counts),catalog=len(metadata),favorites=sum(counts),eligible_users=sum(n>=3 for n in counts),trials=sum(n for n in counts if n>=3),density=sum(counts)/(len(counts)*len(metadata)) if counts and metadata else 0,excluded_reasons=dict(Counter(excluded.values())),min_candidates=min((len(metadata)-n+1 for n in counts if n>=3),default=0))
