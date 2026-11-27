"""Explain existing ranking evidence without fetching data or changing scores."""

def explain(item, mode, details=None, positive=None, cold=False):
    if cold:
        return {'lines': [item['reason'], 'Danh sách được đa dạng hóa để giảm phim quá giống nhau.'], 'scores': None}
    details, positive = details or {}, positive or {}
    movie = item['movie']
    seeds = [details[mid] for mid in item.get('group', ()) if mid in positive and details.get(mid)]
    titles = list(dict.fromkeys(m['title'] for m in seeds if m.get('title')))[:3]
    lines = []
    if seeds:
        source = 'phim yêu thích' if mode == 'favorites' else 'phim bạn đã xem chi tiết'
        lines.append('Phù hợp nhóm ' + source + (': ' + ', '.join(titles) if titles else '.'))
        def genres(m):
            return set(m.get('genre_ids') or []) | {g['id'] for g in m.get('genres') or [] if isinstance(g, dict) and g.get('id') is not None}
        shared = genres(movie) & set().union(*(genres(m) for m in seeds))
        names = sorted({g['name'] for m in [movie, *seeds] for g in m.get('genres') or [] if isinstance(g, dict) and g.get('id') in shared and g.get('name')})
        if names:
            lines.append('Thể loại chung: ' + ', '.join(names[:4]))
    else:
        lines.append('Gợi ý khám phá thêm dựa trên điểm xếp hạng nội bộ.')
    boost = item['cf_boost']
    if boost > 0 and item.get('support', 0) > 0:
        lines.append('Có tín hiệu yêu thích chung từ các tài khoản có sở thích tương đồng.')
    lines.append('Danh sách được đa dạng hóa để giảm phim quá giống nhau.')
    return {'lines': lines, 'scores': {'cb': item['cb_score'], 'boost': boost, 'total': item['score']}}
