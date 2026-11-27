"""Seed-level summaries and paired ablations, conditional on a fixed catalog."""
from collections import defaultdict
from statistics import mean, stdev
from math import sqrt

FIELDS=('precision','recall','f1','hit_rate','ndcg','mrr','diversity','returned','full_k','nonempty','seconds','catalog_coverage')

def aggregate(rows, keys=('scenario','algorithm','k')):
    groups=defaultdict(list)
    for row in rows: groups[tuple(row[k] for k in keys)].append(row)
    result=[]
    for key, group in sorted(groups.items()):
        if len({r['seed'] for r in group})!=len(group): raise ValueError('Duplicate seed')
        out=dict(zip(keys,key), seeds=len(group))
        for f in FIELDS:
            vals=[r[f] for r in group if r.get(f) is not None]
            avg=mean(vals) if vals else None
            sd=stdev(vals) if len(vals)>1 else None
            # Only the prespecified five-seed design receives a t interval (df=4).
            half=2.776445*sd/sqrt(5) if len(vals)==5 else None
            out.update({f+'_mean':avg,f+'_sd':sd,f+'_ci_low':avg-half if half is not None else None,f+'_ci_high':avg+half if half is not None else None})
        result.append(out)
    return result

def ablations(rows):
    lookup={(r['scenario'],r['seed'],r['k'],r['algorithm']):r for r in rows}
    pairs=[('Multi-Interest CB','Traditional Hybrid'),('Traditional Hybrid','Adaptive Hybrid'),('Adaptive Hybrid','Adaptive Hybrid + MMR'),('Random-Based','Adaptive Hybrid + MMR')]
    out=[]
    for (scenario,seed,k,name),a in lookup.items():
        for base,target in pairs:
            if name!=base: continue
            b=lookup[scenario,seed,k,target]
            out.append(dict(scenario=scenario,seed=seed,k=k,algorithm=target+' minus '+base,**{f:b[f]-a[f] if a.get(f) is not None and b.get(f) is not None else None for f in FIELDS}))
    return out
