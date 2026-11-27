import csv,json
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from recommender.movie_quality import is_valid_movie
from recommender.movie_age_rating import evaluate_certifications
from recommender.synthetic_dataset import generate_preferences,describe
from recommender.unified_evaluation import evaluate_snapshot
from recommender.robust_evaluation import aggregate,ablations

class Command(BaseCommand):
    help='Offline fixed-catalog multi-seed evaluation; no TMDB calls or database writes.'
    def add_arguments(self,p):
        p.add_argument('--snapshot',default='synthetic_snapshot_v591.json')
        p.add_argument('--output-dir',default='robust_v592')
        p.add_argument('--quick',action='store_true')
        p.add_argument('--extended',action='store_true',help='Also evaluate preference groups and sparse/dense scenarios')
    def handle(self,*args,**o):
        try:
            data=json.loads(Path(o['snapshot']).read_text(encoding='utf-8'))
            if data['dataset']!='synthetic_v591': raise ValueError('Wrong dataset')
            metadata={int(m):v for m,v in data['metadata'].items()}
            if len(metadata)<32 or any(not is_valid_movie(v) or v['id']!=m or evaluate_certifications(v.get('release_dates') or {}) is not True for m,v in metadata.items()): raise ValueError('Invalid or insufficient verified metadata')
        except (OSError,ValueError,KeyError,TypeError) as e: raise CommandError(str(e)) from e
        seeds=[42] if o['quick'] else [42,123,2026,3407,5678]
        users=10 if o['quick'] else 50
        out=Path(o['output_dir']); out.mkdir(parents=True,exist_ok=True)
        scenarios=[('main',10,20)] + ([('sparse',5,9),('dense',21,30)] if o['extended'] else [])
        rows=[]; stats=[]
        def save(name,items):
            if not items:return
            with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
        for scenario,lo,hi in scenarios:
            for seed in seeds:
                prefs,groups=generate_preferences(metadata,users,lo,hi,seed,return_groups=True)
                stats.append(dict(scenario=scenario,seed=seed,**describe(prefs,metadata,{})))
                targets=[(scenario,None)]
                if o['extended'] and scenario=='main': targets += [('group_'+g,{u for u in groups if groups[u]==g}) for g in sorted(set(groups.values()))]
                for label,target in targets:
                    self.stdout.write(f'{label} seed={seed}: evaluating...',ending='\n');self.stdout.flush()
                    rows.extend(dict(scenario=label,seed=seed,**r) for r in evaluate_snapshot(prefs,metadata,random_seed=seed,target_users=target))
                    save('per_seed.csv',rows)
        save('summary.csv',aggregate(rows));save('ablation.csv',aggregate(ablations(rows)))
        (out/'dataset_summary.json').write_text(json.dumps(dict(quick=o['quick'],extended=o['extended'],seeds=seeds,stats=stats),indent=2),encoding='utf-8')
        self.stdout.write(f'Completed: {out}')
