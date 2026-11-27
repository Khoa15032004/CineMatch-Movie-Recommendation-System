import csv
import json
from collections import defaultdict
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from recommender.models import FavoriteMovie
from recommender.unified_evaluation import evaluate_snapshot
from recommender.movie_quality import is_valid_movie
from recommender.movie_age_rating import evaluate_certifications
from recommender import tmdb_service as tmdb

class Command(BaseCommand):
    help='Capture a verified TMDB metadata snapshot and evaluate favorites offline.'
    def add_arguments(self,p):
        p.add_argument('--snapshot',default='evaluation_snapshot_v59.json')
        p.add_argument('--reuse',action='store_true')
        p.add_argument('--output',default='evaluation_v59.csv')
        p.add_argument('--min-positive',type=int,default=3)
    def handle(self,*args,**opts):
        path=Path(opts['snapshot']); out=Path(opts['output'])
        if opts['min_positive']<3: raise CommandError('min-positive must be >=3')
        if path.resolve()==out.resolve(): raise CommandError('Choose distinct output paths')
        if opts['reuse']:
            data=json.loads(path.read_text(encoding='utf-8'))
        else:
            prefs=defaultdict(list)
            for uid,mid in FavoriteMovie.objects.filter(tmdb_id__gt=0).values_list('user_id','tmdb_id').order_by('user_id','tmdb_id'):
                prefs[uid].append(mid)
            ids=sorted({m for movies in prefs.values() for m in movies}); metadata={}; excluded={}
            for mid in ids:
                try:
                    movie=tmdb.get_movie_details(mid)
                    if movie.get('id')!=mid or not is_valid_movie(movie): excluded[mid]='invalid'; continue
                    decision=evaluate_certifications(movie.get('release_dates') or {})
                    if decision is not True: excluded[mid]='restricted' if decision is False else 'unknown'; continue
                    metadata[mid]=movie
                except tmdb.TMDBError:
                    excluded[mid]='unavailable'
            data=dict(preferences=prefs,metadata=metadata,excluded=excluded)
            path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
        prefs={int(u):ids for u,ids in data['preferences'].items()}
        metadata={int(m):v for m,v in data['metadata'].items() if is_valid_movie(v) and v['id']==int(m) and evaluate_certifications(v.get('release_dates') or {}) is True}
        rows=evaluate_snapshot(prefs,metadata,min_positive=opts['min_positive'])
        with out.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
        self.stdout.write(f'Favorite users={len(prefs)}; catalog={len(metadata)}; excluded={len(data.get("excluded",{}))}; eligible={rows[0]["eligible_users"]}; trials={rows[0]["trials"]}')
        self.stdout.write(f'CSV: {out}; snapshot: {path} (private interaction data; do not share publicly)')
        if not rows[0]['trials']: self.stdout.write(self.style.WARNING('No eligible trials. Blank metrics are not zero accuracy.'))
