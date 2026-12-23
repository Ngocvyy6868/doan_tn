"""Produce reviewable draft labels from the frozen catalog, never from model predictions."""
import json
import re
import hashlib
import unicodedata
from collections import Counter
from pathlib import Path
from review_advisor_eval import read_rows, label

SAMPLE = ['vague-001', 'vague-002', 'complete-001', 'complete-002', 'lookup-005', 'lookup-033', 'lookup-034']


def fold(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', text.lower())
                            if not unicodedata.combining(c)).replace('đ', 'd').split())


def category_label(query, product):
    """Independent predicates for broad product-list queries. None means manual review."""
    cat, s = product['cat'], product['specs']
    if 'windows' in query:
        return cat == 'license' and 'windows' in fold(product['name'])
    if 'tan nhiet nuoc' in query:
        return cat == 'cooler' and s.get('radiator_mm') == 360 and s.get('cooler_type') in ('liquid', 'aio')
    if 'ssd nvme' in query:
        return cat == 'ssd' and s.get('capacity_gb') in (2000, 2048) and 'nvme' in fold(str(s.get('interface')))
    if 'ram ddr5' in query:
        return cat == 'ram' and s.get('ram_type') == 'DDR5'
    if '16gb vram' in query:
        return cat == 'gpu' and s.get('vram_gb') == 16
    if 'socket am5' in query:
        return cat == 'mainboard' and s.get('socket') == 'AM5'
    if 'nguon 750w' in query:
        return cat == 'psu' and s.get('watt') == 750
    if 'cpu amd' in query:
        return cat == 'cpu' and fold(product.get('brand') or '') == 'amd'
    return None


def normalize(row, catalog):
    label(row)
    text = fold(row['messages'][-1])
    flags = []
    ids = row['relevant_product_ids']
    ref = row['reference']
    sheet = row['requirements']
    constraints = {}
    if row['group'] == 'vague':
        intent = 'clarification'
        constraints['missing'] = [k for k in ('ngan_sach', 'muc_dich', 'gom_man_hinh_phim_chuot', 'gom_ban_quyen')
                                  if sheet.get(k) is None]
        if sheet['ngan_sach'] and sheet['muc_dich']:
            flags.append('optional_only')
    elif row['group'] == 'lookup':
        intent = 'price_lookup' if text.startswith('gia ') else 'stock_lookup' if 'con hang' in text else 'product_lookup'
        if ref.startswith('Các sản phẩm phù hợp'):
            candidates = [key for key, p in catalog.items() if category_label(text, p)]
            if candidates:
                ids = sorted(candidates)
                flags.append('category_candidates')
            else:
                flags.append('review_filter')
        elif len(ids) == 1 and ids[0] in catalog:
            p = catalog[ids[0]]
            if p['name'] not in ref:
                flags.append('name_changed')
            else:
                price = format(p['price'], ',').replace(',', '.')
                ref = f"{p['name']}: giá {price} đồng. còn {p['stock']} sản phẩm."
    else:
        intent = 'build_pc'
        budget = sheet['ngan_sach']
        reserve = budget // 5 if sheet['gom_man_hinh_phim_chuot'] else 0
        categories = ['cpu','mainboard','ram','ssd','psu','case']
        if 'card đồ họa rời' in ref:
            categories.append('gpu')
        if sheet['gom_ban_quyen']:
            categories.append('license')
        constraints = {'required_categories': categories, 'max_cost': budget - reserve,
                       'reserve': reserve, 'in_stock': True, 'compatible': True}
        if not ids:
            flags.append('missing_skus')
        present = {catalog[i]['cat'] for i in ids if i in catalog}
        constraints['unlabelled_categories'] = sorted(set(categories) - present)
        if constraints['unlabelled_categories']:
            flags.append('partial_categories')
        flags.append('verify_alternatives')
    if any(i not in catalog or catalog[i]['stock'] <= 0 or catalog[i]['price'] <= 0 for i in ids):
        flags.append('unavailable')
    return {**row, 'intent': intent, 'reference': ref, 'relevant_product_ids': ids,
            'constraints': constraints, 'review_flags': flags, 'label_status': 'pending_review'}


def main():
    base = Path(__file__).resolve().parents[1] / 'data/eval'
    catalog = json.loads((base/'catalog_snapshot.json').read_text(encoding='utf8'))
    source = read_rows(base/'advisor_eval.jsonl')
    rows = {k: normalize(r, catalog) for k, r in source.items()}
    counts = Counter(fold('\n'.join(r['messages'])) for r in rows.values())
    for r in rows.values():
        if counts[fold('\n'.join(r['messages']))] > 1:
            r['review_flags'].append('duplicate')
        label(r)
    for name, keys in [('standardized', rows), ('pilot', SAMPLE)]:
        (base/f'advisor_{name}.jsonl').write_bytes(''.join(json.dumps(rows[k], ensure_ascii=False)+'\n'
                                                            for k in keys).encode())
    audit = {'cases': len(rows), 'flags': Counter(f for r in rows.values() for f in r['review_flags']),
             'changed_references': sum(r['reference'] != source[k]['reference'] for k,r in rows.items()),
             'catalog_sha256': hashlib.sha256('\n'.join(k+'\t'+json.dumps(v, ensure_ascii=False, sort_keys=True)
                                                        for k,v in catalog.items()).encode()).hexdigest()}
    (base/'normalization.json').write_text(json.dumps(audit, indent=2), encoding='utf8')
    print(audit)


if __name__ == '__main__':
    main()
