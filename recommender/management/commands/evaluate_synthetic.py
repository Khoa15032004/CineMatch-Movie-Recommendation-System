import csv
import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from recommender import tmdb_service as tmdb
from recommender.movie_quality import is_valid_movie
from recommender.movie_age_rating import evaluate_certifications
from recommender.synthetic_dataset import generate_preferences, describe
from recommender.unified_evaluation import evaluate_snapshot

class Command(BaseCommand):
    help='Evaluate separately labeled synthetic favorites with verified TMDB metadata.'
    def add_arguments(self,p):
        p.add_argument('--users',type=int,default=50)
        p.add_argument('--catalog',type=int,default=200)
        p.add_argument('--pages',type=int,default=60)
        p.add_argument('--seed',type=int,default=42)
        p.add_argument('--reuse',action='store_true')
        p.add_argument('--snapshot',default='synthetic_snapshot_v591.json')
        p.add_argument('--output',default='synthetic_evaluation_v591.csv')
    def handle(self,*args,**o):
        path=Path(o['snapshot']); out=Path(o['output']); report=out.with_suffix('.summary.json')
        if len({p.resolve() for p in (path,out,report)})!=3: raise CommandError('Choose distinct paths')
        if not 1<=o['users']<=500 or not 32<=o['catalog']<=500 or not 1<=o['pages']<=100: raise CommandError('Invalid users/catalog/pages')
        if o['reuse']:
            data=json.loads(path.read_text(encoding='utf-8'))
            if data.get('dataset')!='synthetic_v591': raise CommandError('Not a synthetic snapshot')
        else:
            metadata={}; excluded={}; seen=set()
            for page in range(1,o['pages']+1):
                try: movies=tmdb.popular_movies(page=page)
                except tmdb.TMDBError as e: raise CommandError('TMDB catalog unavailable; retry later') from e
                for movie in movies:
                    mid=movie.get('id')
                    if not isinstance(mid,int) or mid<=0 or mid in seen: continue
                    seen.add(mid)
                    try: detail=tmdb.get_movie_details(mid)
                    except tmdb.TMDBError: excluded[mid]='unavailable'; continue
                    if not is_valid_movie(detail) or detail['id']!=mid: excluded[mid]='invalid'; continue
                    decision=evaluate_certifications(detail.get('release_dates') or {})
                    if decision is not True: excluded[mid]='restricted' if decision is False else 'unknown'; continue
                    metadata[mid]=detail
                    if len(metadata)>=o['catalog']: break
                self.stdout.write(f'Page {page}: verified {len(metadata)}/{o["catalog"]}')
                if len(metadata)>=o['catalog']: break
            if len(metadata)<o['catalog']: raise CommandError(f'Only {len(metadata)} verified films; increase --pages or reduce --catalog (minimum 32).')
            data=dict(dataset='synthetic_v591',seed=o['seed'],metadata=metadata,excluded=excluded,preferences=generate_preferences(metadata,o['users'],seed=o['seed']))
            path.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        metadata={int(m):v for m,v in data['metadata'].items() if is_valid_movie(v) and v['id']==int(m) and evaluate_certifications(v.get('release_dates') or {}) is True}
        prefs={int(u):ids for u,ids in data['preferences'].items()}
        if len(metadata)!=len(data['metadata']): raise CommandError('Snapshot metadata failed validation')
        summary=describe(prefs,metadata,data['excluded']); summary.update(dataset=data['dataset'],seed=data['seed'])
        self.stdout.write(str(summary)); self.stdout.write('Evaluating; this may take several minutes...')
        rows=evaluate_snapshot(prefs,metadata)
        rows=[dict(dataset=data['dataset'],seed=data['seed'],**r) for r in rows]
        with out.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
        report.write_text(json.dumps(summary,indent=2),encoding='utf-8')
        self.stdout.write(f'CSV: {out}; summary: {report}; snapshot: {path}')
