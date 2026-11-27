import csv
import math
from pathlib import Path
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.views.decorators.http import require_GET

SCENARIOS = {'main':'Standard','sparse':'Sparse','dense':'Dense','group_random':'Random','group_moderate':'Moderate','group_strong':'Strong'}
METRICS = {'recall':'Recall','precision':'Precision','ndcg':'NDCG','mrr':'MRR','diversity':'Diversity','catalog_coverage':'Catalog Coverage','full_k':'Full-K Rate'}

def read_rows(filename, scenario, k, metric):
    path = Path(settings.BASE_DIR)/'evaluation_results'/filename
    rows = []
    with path.open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            if r['scenario'] != scenario or int(r['k']) != k:
                continue
            values = [float(r[metric+'_'+suffix])*100 for suffix in ('mean','ci_low','ci_high')]
            if not all(math.isfinite(v) for v in values):
                raise ValueError('Invalid metric')
            rows.append(dict(name=r['algorithm'],mean=values[0],low=values[1],high=values[2],width=format(max(0,min(100,values[0])),'.4f'),seeds=int(r['seeds'])))
    return rows

@staff_member_required
@require_GET
def evaluation_dashboard(request):
    scenario = request.GET.get('scenario','main')
    metric = request.GET.get('metric','recall')
    k = request.GET.get('k','12')
    if scenario not in SCENARIOS: scenario='main'
    if metric not in METRICS: metric='recall'
    if k not in ('5','10','12'): k='12'
    rows, ablation, error = [], [], ''
    try:
        rows=read_rows('summary.csv',scenario,int(k),metric)
        ablation=read_rows('ablation.csv',scenario,int(k),metric)
        if not rows: error='Không có kết quả cho lựa chọn này.'
    except (OSError, ValueError, KeyError, csv.Error):
        error='Không thể đọc kết quả thực nghiệm. Kiểm tra thư mục evaluation_results.'
    return render(request,'recommender/evaluation_dashboard.html',dict(rows=rows,ablation=ablation,error=error,scenario=scenario,metric=metric,k=k,scenarios=SCENARIOS,metrics=METRICS))
