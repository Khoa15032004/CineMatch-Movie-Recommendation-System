"""Fixed-catalog, favorites-only offline evaluation. No database writes."""
from collections import Counter
from random import Random
from math import log, log2, sqrt
from itertools import combinations
from time import perf_counter
from .interest_groups import rank_groups, features, cluster
from .collaborative_filtering import collaborative_details
from .adaptive_hybrid import hybrid_score
from .diversity_ranking import diversity_order, redundancy
from .movie_features import extract_features

NAMES = ('Popularity-Based','Multi-Interest CB','User-Based CF','Item-Based CF','Advanced CF','Traditional Hybrid','Adaptive Hybrid','Adaptive Hybrid + MMR')

def metrics(top, heldout, k, feature_map):
    rank = top.index(heldout)+1 if heldout in top else 0
    hit = int(bool(rank))
    pairs = list(combinations(top, 2))
    return dict(precision=hit/k, recall=hit, f1=2*hit/(k+1), hit_rate=hit,
                ndcg=1/log2(rank+1) if rank else 0., mrr=1/rank if rank else 0.,
                diversity=sum(1-redundancy(feature_map[a],feature_map[b]) for a,b in pairs)/len(pairs) if pairs else 0.,
                returned=len(top), full_k=int(len(top)==k), nonempty=int(bool(top)))

def evaluate_snapshot(preferences, metadata, ks=(5,10,12), min_positive=3, random_seed=None, target_users=None):
    if min_positive < 3 or not ks or any(k<1 for k in ks):
        raise ValueError('Require min_positive >= 3 and positive K')
    catalog=set(metadata)
    prefs={u:set(ids)&catalog for u,ids in preferences.items()}
    eligible={u:ids for u,ids in prefs.items() if len(ids)>=min_positive and (target_users is None or u in target_users)}
    fm={m:extract_features(movie) for m,movie in metadata.items()}
    names=NAMES + (("Random-Based",) if random_seed is not None else ())
    totals={(name,k):Counter() for name in names for k in ks}
    covered={key:set() for key in totals}
    trials=0
    for uid, ids in sorted(eligible.items()):
        for heldout in sorted(ids):
            trials+=1
            train={u:{m:1. for m in movies if u!=uid or m!=heldout} for u,movies in prefs.items()}
            seen=set(train[uid]); candidates=sorted(catalog-seen)
            movies=[metadata[m] for m in candidates]; details={m:metadata[m] for m in sorted(seen)}
            ranks={}; times={}
            def timed(name, fn):
                start=perf_counter(); ranks[name]=fn(); times[name]=perf_counter()-start
            def order(scores):
                return sorted(scores,key=lambda m:(-scores[m],m))
            timed(NAMES[0],lambda:order({m:sum(m in x for x in train.values()) for m in candidates}))
            start=perf_counter()
            groups=cluster({m:features(v) for m,v in details.items()})
            strength={tuple(g):sqrt(len(g)) for g in groups}
            langs=Counter(v.get('original_language') for v in details.values() if v.get('original_language'))
            cb={}; group_map={}
            for movie,(sim,group) in zip(movies,rank_groups(details,movies,train[uid])):
                quality=max(0.,min(float(movie.get('vote_average') or 0)/10,1.))*min(1.,log(1+max(0,int(movie.get('vote_count') or 0)))/log(1001))
                mid=movie['id']; cb[mid]=.82*sim+.10*quality+.08*langs.get(movie.get('original_language'),0)/(sum(langs.values()) or 1); group_map[mid]=group
            ranks[NAMES[1]]=order(cb); cb_time=perf_counter()-start; times[NAMES[1]]=cb_time
            start=perf_counter(); cf=collaborative_details(uid,train); cf_time=perf_counter()-start
            for name,field in zip(NAMES[2:5],('user_score','item_score','score')):
                timed(name,lambda field=field:order({m:cf[m][field] for m in candidates if m in cf and cf[m][field]>0})); times[name]+=cf_time
            timed(NAMES[5],lambda:order({m:.65*cb[m]+.35*cf.get(m,{}).get('score',0.) for m in candidates})); times[NAMES[5]]+=cb_time+cf_time
            start=perf_counter(); adaptive={m:round(100*hybrid_score(cb[m],cf.get(m,{}).get('score'),cf.get(m,{}).get('support',0)),1) for m in candidates}
            ranks[NAMES[6]]=order(adaptive); times[NAMES[6]]=cb_time+cf_time+perf_counter()-start
            timed(NAMES[7],lambda:[x['movie']['id'] for x in diversity_order([dict(movie=metadata[m],score=adaptive[m],group=group_map[m]) for m in candidates],strength,limit=max(ks))]); times[NAMES[7]]+=times[NAMES[6]]
            if random_seed is not None:
                timed("Random-Based", lambda: Random(f"{random_seed}:{uid}:{heldout}").sample(candidates,len(candidates)))
            for name in names:
                for k in ks:
                    key=(name,k); top=ranks[name][:k]; totals[key].update(metrics(top,heldout,k,fm)); totals[key]['seconds']+=times[name]; covered[key].update(top)
    rows=[]
    for (name,k),stat in totals.items():
        row=dict(algorithm=name,k=k,trials=trials,eligible_users=len(eligible),catalog_size=len(catalog))
        row.update({field:stat[field]/trials if trials else None for field in ('precision','recall','f1','hit_rate','ndcg','mrr','diversity','returned','full_k','nonempty','seconds')})
        row['catalog_coverage']=len(covered[name,k])/len(catalog) if catalog and trials else None
        rows.append(row)
    return rows
