"""Second-stage ranking for a single part category, after the cross-encoder."""
from .catalog import number


def rerank_parts(ranked, by_id, sheet):
    purpose = sheet.get('muc_dich')
    budget = sheet.get('ngan_sach')
    if not purpose or not budget or len(ranked) < 2 or sheet.get('khong_gioi_han_ngan_sach'):
        return ranked
    if sheet.get('gom_man_hinh_phim_chuot'):
        budget *= .8
    cat = by_id[ranked[0]]['cat']
    if any(by_id[k]['cat'] != cat for k in ranked):
        return ranked
    light = purpose in ('van_phong', 'hoc_tap')
    targets = {'ram': ('capacity_gb', 8 if light and budget < 15000000 else
                       32 if not light and budget >= 35000000 else 16),
               'ssd': ('capacity_gb', 500 if budget < 25000000 else 1000),
               'cpu': ('cores', 4 if light else 6),
               'gpu': ('vram_gb', 12 if purpose == 'ai' else 8 if budget >= 25000000 else 6)}
    if cat not in targets:
        return ranked
    field, target = targets[cat]
    pool = ranked[:8]
    def score(pair):
        rank, key = pair
        product = by_id[key]
        capacity = number(product['specs'].get(field))
        fit = min(1, capacity / target) if capacity else 0
        # Reward meeting a useful capacity without exhausting a small budget.
        cost = product['price'] / budget
        return rank / len(pool) + (1 - fit) + (3 if light else 1) * cost
    return [k for _, k in sorted(enumerate(pool), key=score)] + ranked[len(pool):]
