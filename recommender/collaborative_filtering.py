"""Implicit CF with user/item evidence and conservative confidence."""
from collections import defaultdict
from math import sqrt
from .models import FavoriteMovie


def build_preferences():
    preferences = defaultdict(dict)
    for uid, mid in FavoriteMovie.objects.filter(tmdb_id__gt=0).values_list('user_id', 'tmdb_id'):
        preferences[uid][mid] = 1.0
    return preferences


def collaborative_details(user_id, preferences=None, min_overlap=2):
    preferences = build_preferences() if preferences is None else preferences
    sets = {uid: set(items) for uid, items in preferences.items()}
    target = sets.get(user_id, set())
    minimum = max(2, min_overlap)
    if len(target) < minimum:
        return {}
    users_by_item = defaultdict(set)
    evidence = defaultdict(set)
    user_sum = defaultdict(float)
    total = 0.0
    for uid, items in sets.items():
        if uid == user_id:
            continue
        for mid in items:
            users_by_item[mid].add(uid)
        overlap = len(target & items)
        if overlap < minimum:
            continue
        sim = overlap / sqrt(len(target)*len(items)) * overlap/(overlap+3)
        total += sim
        for mid in items-target:
            user_sum[mid] += sim
            evidence[mid].add(uid)
    # Item co-occurrence uses other users only; require repeated evidence.
    item_sum = defaultdict(float)
    for seed in sorted(target):
        owners = users_by_item[seed]
        for uid in owners:
            for mid in sets[uid]-target:
                if mid in item_sum or mid in user_sum:
                    continue
                item_sum[mid] = 0.0
    for mid in sorted(set(item_sum) | set(user_sum)):
        owners = users_by_item[mid]
        similarities = []
        for seed in sorted(target):
            seed_owners = users_by_item[seed]
            common = owners & seed_owners
            n = len(common)
            if n >= 2:
                similarities.append(n/sqrt(len(owners)*len(seed_owners))*n/(n+3))
                evidence[mid].update(common)
        item_sum[mid] = sum(similarities)/len(target)
    result = {}
    for mid in sorted(set(user_sum) | set(item_sum)):
        support = len(evidence[mid])
        if not support:
            continue
        user_score = user_sum[mid]/max(1.0, total)
        item_score = item_sum[mid]
        confidence = support/(support+2)
        # Renormalize branch weights only when both branches provide evidence.
        raw = .6*user_score+.4*item_score if user_score and item_score else user_score or item_score
        result[mid] = {'score': min(1.0, raw*confidence), 'support': support,
                       'confidence': confidence, 'user_score': user_score, 'item_score': item_score}
    return result


def collaborative_scores(user_id, preferences=None, min_overlap=2):
    details = collaborative_details(user_id, preferences, min_overlap)
    return ({mid: d['score'] for mid,d in details.items()},
            {mid: d['support'] for mid,d in details.items()})
