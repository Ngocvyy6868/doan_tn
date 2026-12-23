"""Render the actual inputs to the advisor, independently of evaluation labels."""

CATEGORIES = {'cpu': 'CPU', 'gpu': 'card đồ họa rời', 'ram': 'RAM', 'mainboard': 'mainboard',
              'cooler': 'tản nhiệt', 'psu': 'nguồn', 'ssd': 'SSD', 'case': 'case',
              'license': 'bản quyền phần mềm'}
PURPOSES = {'lap_trinh': 'lập trình', 'do_hoa': 'đồ họa', 'ai': 'chạy AI', 'gaming': 'chơi game',
            'van_phong': 'văn phòng', 'hoc_tap': 'học tập', 'video': 'dựng video'}


def money(value):
    return f'{value:,}'.replace(',', '.') + ' đồng'


def product_evidence(products):
    lines = []
    for p in products:
        category = CATEGORIES.get(p['cat'], p['cat'])
        lines.append(f"{category} | {p['name']} | Giá {money(p['price'])} | Còn {p['stock']} sản phẩm.")
    return '\n'.join(lines)


def build_evidence(result):
    sheet = result.get('requirements', {})
    budget = result.get('budget')
    total = result.get('total')
    if result.get('stage') != 'recommendation' or not budget or total is None:
        return ''
    reserve = result.get('peripheral_reserve') or 0
    usable = budget - reserve
    purpose = PURPOSES.get(sheet.get('muc_dich'), 'chưa rõ')
    peripherals = ('đã gồm' if reserve else 'chưa gồm')
    windows = 'đã tính' if any(p['cat'] == 'license' for p in result['products']) else 'chưa tính'
    lines = [f'Phiếu nhu cầu: PC {purpose}, ngân sách {money(budget)}.',
             f'Ngân sách {peripherals} màn hình, bàn phím, chuột. Dự phòng {money(reserve)} ({reserve/budget:.0%}).',
             f'Báo giá {windows} Windows bản quyền. Ngân sách khả dụng {money(usable)}. Tổng tiền {money(total)}.']
    if usable:
        lines.append(f'Chênh lệch so với ngân sách khả dụng: {(total-usable)/usable:+.2%}.')
    for check in result.get('checks', []):
        lines.append(f"{check['code']} {check['rule']}: {check['status']} ({check['severity']}) — {check['message']}")
    return '\n'.join(lines)


def evidence_contexts(result, retrieved):
    products = result.get('products') or []
    if not products:
        return list(retrieved)
    # Keep raw search results intact. This additional record covers selections made
    # outside top-k (e.g. the PSU picked by assembly or the Windows license).
    return [product_evidence(products), *retrieved]
