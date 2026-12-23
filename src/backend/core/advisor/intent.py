"""Route explicit requests before merging the previous PC requirements."""
import re
from .catalog import fold, available

CATEGORIES = {'cpu':'cpu','xeon':'cpu','ryzen':'cpu','gpu':'gpu','vga':'gpu','rtx':'gpu',
              'gtx':'gpu','radeon':'gpu','vram':'gpu','ram':'ram','ssd':'ssd','nguon':'psu',
              'case':'case','main':'mainboard','mainboard':'mainboard','windows':'license','tan nhiet':'cooler'}
FILLER = set('cho toi em minh shop ben ban cua hang co kinh doanh con nao khong ko k gia bao nhieu tien dong loai xem thong so ton kho hay san pham can tim mua voi xin hoi nay do a nhe socket liet ke giup dang quyen specs spec'.split())


def clean(text):
    return re.sub(r'(\d)\s+(tb|gb|w|mm)\b(?!/)', r'\1\2', fold(text)).strip(' .?!')


def detect(message):
    t = clean(message)
    if re.search(r'\b(thoi tiet|bong da|nau an|lam tho|viet tho)\b', t):
        return 'out_of_scope'
    if re.search(r'\b(tuong thich|lap vua|chay duoc voi|dung duoc voi)\b', t):
        return 'compatibility'
    if re.search(r'\b(so sanh|vs|khac nhau)\b', t):
        return 'compare'
    if re.search(r'\b(nang cap|upgrade)\b', t):
        return 'upgrade'
    if re.search(r'\b(build|lap|rap|cau hinh|ngan sach|bo pc|may tinh|co roi|tinh luon|khong can|doi sang|thay bang)\b', t):
        return None
    if re.search(r'\b(choi game|gaming|do hoa|lap trinh|van phong|hoc tap|dung video)\b', t) and not re.search(
            r'\b(card do hoa|vram|rtx|gtx|thong so|con hang|liet ke|co ban)\b', t):
        return None
    if re.search(r'\b(gia|bao nhieu tien)\b', t):
        return 'price_lookup'
    if re.search(r'\b(con hang|ton kho)\b', t):
        return 'stock_lookup'
    if re.search(r'\b(liet ke|dang ban|thong so|co ban|kinh doanh|specs?)\b', t) or (
            re.search(r'\b(co|con|tim|xem)\b', t) and re.search(r'\b('+'|'.join(CATEGORIES)+r')\b', t)):
        return 'product_lookup'


def terms(text):
    return set(re.findall('[a-z0-9]+', clean(text))) - FILLER


def candidates(message, catalog, metadata=True):
    t = clean(message)
    cat = next((v for k,v in CATEGORIES.items() if re.search(r'\b'+k+r'\b',t)), None)
    wanted = terms(t) - set('cpu ram ssd nguon main mainboard gpu vga tan nhiet vram case'.split())
    if cat == 'gpu' and 'card do hoa' in t:
        wanted -= {'card','do','hoa'}
    if not cat and not wanted:
        return []
    matches = []
    for p in catalog:
        if not available(p) or (cat and p['cat'] != cat):
            continue
        s = p.get('specs') or {}
        name = ' '.join(str(p.get(k,'')) for k in ('name','brand','sku'))
        tokens = terms(name)
        if metadata:
            tokens |= terms(' '.join(str(s.get(k,'')) for k in ('ram_type','interface','socket','cooler_type')))
            for key, unit in [('watt','w'),('capacity_gb','gb'),('vram_gb','gb'),('radiator_mm','mm')]:
                value = s.get(key)
                if value:
                    tokens.add(f'{value}{unit}')
                    if unit == 'gb' and isinstance(value,int) and value >= 1000 and (value%1000==0 or value%1024==0):
                        tokens.add(f'{value//(1024 if value%1024==0 else 1000)}tb')
            if s.get('cooler_type') in ('liquid','aio'):
                tokens.add('nuoc')
        if wanted <= tokens:
            matches.append(p)
    return matches
