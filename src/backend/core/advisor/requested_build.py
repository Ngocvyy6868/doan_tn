"""Resolve a pasted parts list against the current catalog."""
import re

from .catalog import available, fold, number
from .rules import LIQUID, blocked, check_build


CATEGORIES = {
    'cpu': 'cpu', 'mainboard': 'mainboard', 'ram': 'ram', 'vga': 'gpu', 'gpu': 'gpu',
    'ssd': 'ssd', 'psu': 'psu', 'tan nhiet': 'cooler', 'tan nhiet nuoc': 'cooler', 'case': 'case',
}
CATEGORIES.update({'ban phim':'keyboard','chuot':'mouse','main':'mainboard','bo mach chu':'mainboard','nguon':'psu','bo nguon':'psu',
                   'vo case':'case','vo may tinh':'case','card do hoa':'gpu','card man hinh':'gpu',
                   'bo xu ly':'cpu','bo nho ram':'ram','o cung ssd':'ssd','cooler':'cooler','hdd':'hdd'})
PART_LINE = re.compile(r'^('+'|'.join(sorted(CATEGORIES,key=len,reverse=True))+r')(?:\s*[:–-]\s*|\s+)(.+)$')
HINTS = [
    ('mainboard',r'\b[abhxz]\d{3}[a-z]*\b'),
    ('gpu',r'\b(?:rtx|gtx|rx)\s*\d{3,4}'),
    ('cpu',r'\b(?:ryzen|xeon|i[3579][ -]?\d{4,5}|core ultra|[rR][3579]\s+\d{4})'),
    ('ssd',r'\b(?:nvme|ssd|[89]\d0 pro)\b'),
    ('ram',r'\bddr\s*[345]\b'),
    ('psu',r'\b\d{3,4}\s*w\b'),
    ('cooler',r'\b(?:aio|masterliquid|liquid freezer)\b'),
]
CAPACITY = re.compile(r'(\d+)\s*[x×]\s*(\d+)\s*gb')
BRANDS = {
    'adata', 'asus', 'corsair', 'coolermaster', 'gigabyte', 'gskill', 'kingston',
    'msi', 'patriot', 'samsung', 'teamgroup', 'zotac', 'asrock', 'pny', 'lexar',
}


def tokens(text):
    normalized = re.sub(r'\bcooler\s*master\b', 'coolermaster', fold(text))
    normalized = re.sub(r'\b(rtx|gtx|rx|ddr|i[3579])[- ]*(?=\d)',r'\1 ',normalized)
    normalized = re.sub(r'\b(\d+)\s*(gb|tb|mhz|w|mm)\b',r'\1\2',normalized)
    normalized = re.sub(r'\b(\d{4})(ti|super|xtx|xt)\b',r'\1 \2',normalized)
    normalized = re.sub(r'\br([3579])\s+(?=\d{4})',r'ryzen \1 ',normalized)
    normalized = re.sub(r'\bg[.\s]*skill\b', 'gskill', normalized)
    normalized = re.sub(r'\bden\b', 'black', normalized)
    return set(re.findall(r'[a-z0-9]+', normalized))


def requested_parts(message, catalog=()):
    """Parse names without letting ordinary budget/stock questions become quotes."""
    parts = []
    lines = re.split(r'[\n\\;]+|,\s+(?=[A-Za-zÀ-ỹ])',message)
    if len(lines)==1 and re.search(r'\b(?:build|lap may|lap pc|tu van|choi game|can mua|muon mua|tim giup|so sanh|bao gia|gia bao|con hang|bao hanh|nang cap|co ban|thong so|trieu|ngan sach|tuong thich|co san|ton kho|muc dich)\b|\d+\s*(?:tr|cu)\b',fold(message)):
        return []
    for line in lines:
        line = re.sub(r'^(?:[•*–-]|\d{1,2}[.)])\s*','',line.strip()).strip()
        line = re.sub(r'\s+[—–-]?\s*\d{1,3}(?:[., ]\d{3})+\s*(?:₫|đ|VND)$','',line,flags=re.I)
        text = fold(line)
        # Bare peripherals in a budget list are not named products.
        if re.fullmatch(r'(?:ban phim|phim|chuot|man hinh|mouse|keyboard|monitor)[.!?]*', text):
            continue
        if not text or re.search(r'\b(?:ngan sach|trieu|bao nhieu|con hang|tuong thich|so sanh|co ban|thong so|doi sang|nang cap)\b',text):
            continue
        if re.search(r'^(?:build|lap|rap|tu van|bao gia|gia|cho minh|shop|minh can|toi muon)\b',text) or '?' in line:
            continue
        match = PART_LINE.fullmatch(text)
        if match:
            if CATEGORIES[match[1]] in ('mouse','keyboard') and not re.search(r'\d',text):
                continue
            parts.append((CATEGORIES[match[1]], line[match.start(2):]))
            continue
        if not re.search(r'\d',text) and len(lines)==1 and len(text.split())<2:
            continue
        exact = next((p for p in catalog if any(text==fold(p.get(k) or '') for k in ('name','id','sku'))),None)
        category = exact['cat'] if exact else next((c for c,pattern in HINTS if re.search(pattern,text)),None)
        if not category and (len(lines)>1 or re.search(r'\d',text)):
            cats = {p['cat'] for p in catalog if matches(p,line)}
            if len(cats)==1:
                category = cats.pop()
        if not category and re.fullmatch(r'(?:danh sach|cau hinh|linh kien|san pham|ten san pham|bao gia)[: ]*',text):
            continue
        if category or len(lines)>1:
            parts.append((category,line))
    if not any(cat for cat,_ in parts):
        return []
    if len(parts)>1 and len({cat for cat,_ in parts if cat})==1 and any(not c for c,_ in parts):
        return []
    return parts


def matches(product, label):
    if fold(label) in {fold(product.get(key) or '') for key in ('id', 'sku', 'name')}:
        return True
    specs = product.get('specs', {})
    capacity = CAPACITY.search(fold(label)) if product['cat'] == 'ram' else None
    if capacity:
        modules, per_module = map(int, capacity.groups())
        if specs.get('modules') != modules or specs.get('capacity_gb') != modules * per_module:
            return False
        label = CAPACITY.sub('', fold(label))
    name = ' '.join(str(product.get(key) or '') for key in ('name', 'sku', 'brand'))
    requested = tokens(label)
    actual = tokens(name)
    for field, unit in [('watt','w'),('capacity_gb','gb'),('vram_gb','gb'),('speed_mhz','mhz')]:
        value = specs.get(field)
        if value:
            actual.add(f'{value}{unit}')
            if field=='capacity_gb' and isinstance(value,int) and value>=1000:
                for scale in (1000,1024):
                    if value%scale==0:
                        actual.add(f'{value//scale}tb')
    actual |= tokens(str(specs.get('ram_type') or '')+' '+str(specs.get('interface') or ''))
    if product['cat']=='psu' and specs.get('watt'):
        watts = re.search(r'\b(\d+)\s*w\b',fold(label))
        if watts and int(watts[1])!=specs['watt']:
            return False
    if product['cat']=='gpu' and requested & {'rtx','gtx','rx'}:
        variants = {'ti','super','xt','xtx'}
        if requested & variants != tokens(product['name']) & variants:
            return False
    if product['cat']=='ram':
        size = re.search(r'\b(\d+)\s*gb\b',fold(label))
        if size and specs.get('capacity_gb') and int(size[1])!=specs['capacity_gb']:
            return False
    return bool(requested) and requested <= actual


def brand_key(value):
    return ''.join(sorted(tokens(value)))


def spec_filter(label, category, reference):
    text = fold(label)
    specs = reference.get('specs', {}) if reference else {}
    if category == 'ram':
        if re.search(r'\br\s*-?\s*dimm\b', f'{text} {fold(specs.get("module_type", ""))}'):
            return None
        kit = CAPACITY.search(text)
        memory = re.search(r'\bddr\s*([345])\b', text)
        speed = re.search(r'\b(\d{4,5})\s*(?:mhz|mt/s)\b', text)
        capacity = re.search(r'\b(\d+)\s*gb\b', text)
        if kit:
            modules, per_module = map(int, kit.groups())
        else:
            modules = number(specs.get('modules'))
            total = int(capacity[1]) if capacity else number(specs.get('capacity_gb'))
            per_module = total / modules if modules and total else None
        generation = f'ddr{memory[1]}' if memory else fold(specs.get('ram_type') or '')
        minimum_speed = int(speed[1]) if speed else number(specs.get('speed_mhz'))
        if not all((modules, per_module, generation, minimum_speed)):
            return None

        def ram_quantity(product):
            s = product.get('specs', {})
            count = number(s.get('modules'))
            size = number(s.get('capacity_gb'))
            registered = re.search(r'\br\s*-?\s*dimm\b', fold(f'{product.get("name", "")} {s.get("module_type", "")}'))
            if (registered or not count or not size or modules % count or size / count != per_module
                    or fold(s.get('ram_type', '')) != generation
                    or (number(s.get('speed_mhz')) or 0) < minimum_speed):
                return 0
            return int(modules / count)

        return ram_quantity

    if category == 'gpu':
        chip = re.search(r'\b(?:rtx|gtx|rx)\s*\d{3,4}(?:\s+(?:ti|super|xtx|xt))?\b', text)
        memory = re.search(r'\b(\d+)\s*gb\b', text)
        if chip and (memory or number(specs.get('vram_gb'))):
            target = re.sub(r'\s+', '', chip[0])
            minimum = int(memory[1]) if memory else number(specs['vram_gb'])

            def gpu_quantity(product):
                s = product.get('specs', {})
                model = re.search(r'\b(?:rtx|gtx|rx)\s*\d{3,4}(?:\s+(?:ti|super|xtx|xt))?\b',
                                  fold(s.get('chip', '')))
                return int(bool(model and re.sub(r'\s+', '', model[0]) == target
                                and (number(s.get('vram_gb')) or 0) >= minimum))

            return gpu_quantity

    equal, minimum = {}, {}
    if category == 'ssd':
        size = re.search(r'\b(\d+)\s*(tb|gb)\b', text)
        interface = 'nvme' if 'nvme' in text or 'pcie' in text else 'sata' if 'sata' in text else specs.get('interface')
        capacity = int(size[1]) * (1000 if size[2] == 'tb' else 1) if size else number(specs.get('capacity_gb'))
        generation = re.search(r'\bpcie\s*(\d+)', text)
        if not interface or not capacity:
            return None
        equal = {'interface': interface}
        minimum = {'capacity_gb': capacity}
        if generation:
            minimum['pcie_gen'] = int(generation[1])
    elif category == 'psu':
        watt = re.search(r'\b(\d{3,4})\s*w\b', text)
        capacity = int(watt[1]) if watt else number(specs.get('watt'))
        if not capacity:
            return None
        minimum = {'watt': capacity}
        if specs.get('modular') is True:
            equal['modular'] = True
    elif category == 'cooler':
        radiator = re.search(r'\b(120|140|240|280|360|420)(?:\s*mm)?\b', text)
        if not radiator or not (re.search(r'masterliquid|aio|tan nhiet nuoc', text) or specs.get('cooler_type') in LIQUID):
            return None
        minimum = {'radiator_mm': int(radiator[1])}
    elif category == 'cpu' and all(specs.get(key) for key in ('socket', 'cores', 'threads')):
        equal = {'socket': specs['socket']}
        minimum = {key: number(specs[key]) for key in ('cores', 'threads')}
        if specs.get('has_igpu') is True:
            equal['has_igpu'] = True
    elif category == 'mainboard' and all(specs.get(key) for key in ('socket', 'ram_type', 'chipset')):
        equal = {key: specs[key] for key in ('socket', 'ram_type', 'chipset')}
    elif category == 'case' and specs.get('supported_mb'):
        equal = {'supported_mb': specs['supported_mb']}
        minimum = {key: value for key in ('max_gpu_length_mm', 'max_cooler_height_mm')
                   if (value := number(specs.get(key))) is not None}
        if len(minimum) != 2:
            return None
    else:
        return None

    def quantity(product):
        s = product.get('specs', {})
        return int((category != 'cooler' or fold(s.get('cooler_type', '')) in LIQUID)
                   and all(fold(s.get(key)) == fold(value) for key, value in equal.items())
                   and all(value is not None and (number(s.get(key)) or 0) >= value for key, value in minimum.items()))

    return quantity


def suggest_replacements(missing, catalog, chosen):
    pending = list(chosen)
    suggestions = []
    for category, label, reference in missing:
        get_quantity = spec_filter(label, category, reference)
        if get_quantity is None:
            continue
        requested_brand = brand_key(reference.get('brand', '')) if reference else ''
        candidates = []
        for product in catalog:
            if product['cat'] != category or not available(product):
                continue
            brand = brand_key(product.get('brand', ''))
            if not brand or brand == requested_brand or brand in tokens(label) & BRANDS:
                continue
            quantity = get_quantity(product)
            if not quantity or quantity > product['stock']:
                continue
            adjusted = product
            if category == 'ram' and quantity > 1:
                specs = product['specs']
                adjusted = {**product, 'specs': {**specs, 'modules': number(specs['modules']) * quantity,
                                                'capacity_gb': number(specs['capacity_gb']) * quantity}}
            checks = check_build([*pending, adjusted], final=False)
            if not blocked(checks):
                candidates.append((product['price'] * quantity, product['id'], quantity, adjusted, product))
        if candidates:
            total, _, quantity, adjusted, product = min(candidates, key=lambda item: item[:2])
            pending.append(adjusted)
            suggestions.append({'requested': label, 'product': product, 'quantity': quantity, 'total': total,
                                'requires_verification': any(c['status'] != 'pass' for c in
                                                             check_build(pending, final=False))})
    return suggestions


def quote_requested_build(parts, catalog, sheet):
    errors, chosen, missing, seen = [], [], [], set()
    options = []
    for category, label in parts:
        if not category:
            errors.append(f'Chưa nhận diện được linh kiện “{label}”.')
            continue
        if category in seen:
            errors.append(f'Có nhiều lựa chọn cùng nhóm: {label}.')
            continue
        seen.add(category)
        matching = [p for p in catalog if p['cat'] == category and matches(p, label)]
        exact = [p for p in matching if fold(label) in [fold(p.get(k) or '') for k in ('sku','id','name')]]
        matching = exact or matching
        candidates = [p for p in matching if available(p)]
        if len(candidates) == 1:
            chosen.append(candidates[0])
        elif candidates:
            options.append({'requested':label,'products':candidates})
        else:
            errors.append(f'Chưa tìm thấy {label} trong danh mục còn hàng.')
            missing.append((category, label, matching[0] if len(matching) == 1 else None))
    for option in options:
        def rank(product):
            checks = check_build([*chosen,product], final=False)
            return (blocked(checks),product['price'],product['id'])
        top = sorted(option['products'],key=rank)[:3]
        option['products'] = top
        option['blocked_ids'] = [p['id'] for p in top if rank(p)[0]]
    total = sum(p['price'] for p in chosen)
    checks = check_build(chosen)
    budget = sheet.get('ngan_sach')
    return {'products': chosen, 'checks': checks, 'errors': errors, 'part_options':options,
            'replacement_suggestions': suggest_replacements(missing, catalog, chosen),
            'total': total if chosen else None, 'budget': budget, 'proposal': 'requested_build',
            'over_budget': max(0, total - budget) if budget is not None else 0,
            'can_add_to_cart': not errors and not options and not blocked(checks)}
