"""Customer-facing answers only. Evaluation invokes pipeline.respond directly."""
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from .advisor.catalog import fold
from .advisor.intent import detect
from .advisor.retrieval import embed
from .advisor_reviews import GROUPS, key, resolve
from .models import AdvisorReview, SupportCase

CLARIFICATIONS = json.loads(Path(__file__).with_name('clarification_index.json').read_text(encoding='utf8'))
DYNAMIC = re.compile(r'\b(gia|bao nhieu tien|ton kho|con hang|het hang|khuyen mai|giam gia|flash sale|ma don|don cua|trang thai don|con san|con bao nhieu)\b')
PARTS = re.compile(r'\b(laptop|pc|cpu|mainboard|ram|ssd|hdd|gpu|vga|nguon|case|man hinh|chuot|ban phim|sac|pin|phu kien|xeon|intel|amd|asus|dell|hp|lenovo|acer|msi|macbook|gaming|do hoa|van phong|lap trinh|[a-z]*\d+[a-z0-9]*)\b')
TOPICS = re.compile(r'\b(bao hanh|doi tra|sua chua|tra gop|giao hang|thanh toan|hoan tien|nang cap|ve sinh|hoa don|mat khau|dang nhap|thue|cu|moi)\b')
VOLATILE = re.compile(r'₫|\d[\d., ]*\s*(?:đ|vnd|triệu|đồng)\b|(?:còn|hết) hàng|tồn kho|khuyến mãi', re.I)


def canonical(text):
    text = fold(key(text))
    text = re.sub(r'\b(may tinh xach tay|may xach tay|notebook)\b','laptop',text)
    return re.sub(r'\b(may tinh ban|may ban)\b','pc',text)


def category_sale(text):
    # Restrict paraphrase expansion to standalone sales questions.
    match = re.fullmatch(
        r'(?:(?:ben|shop|minh|em|toi|ban|cho|hoi|techzone|cua hang) )*'
        r'(?:co ban|co|kinh doanh|muon mua|can mua|mua|ban|co kinh doanh|cung cap) (laptop|pc|may in|may tinh bang)'
        r'(?: (?:nao|khong|ko|k|chu|a|vay|shop|nhi))*(?:[?!])?',text)
    return match[1] if match else None


def safe_pair(a,b):
    if set(PARTS.findall(a)) != set(PARTS.findall(b)) or set(TOPICS.findall(a)) != set(TOPICS.findall(b)):
        return False
    if any((word in a) != (word in b) for word in ('khong can','khong mua','khong ban','khong muon')):
        return False
    if 'laptop' in a and not TOPICS.search(a):
        # A generic category question must not cover a model or an accessory.
        allowed = set('ben minh ban shop cua hang co kinh doanh laptop khong ko k vay a em toi muon mua cho hoi techzone cung cap dang nao nhung dong loai'.split())
        if (set(a.split())-allowed) != (set(b.split())-allowed):
            return False
    return True


@lru_cache(maxsize=8)
def vectors(model, texts):
    return embed(list(texts))


def match_question(text, candidates):
    """Return the database row, origin and score. Ambiguous answers fall back to normal chat."""
    query = canonical(text)
    pool = []
    for question, row in candidates:
        candidate = canonical(question)
        if key(question)==key(text):
            return row,'exact',1.0
        if category_sale(query) and category_sale(query)==category_sale(candidate):
            pool.append((query,row))
        elif safe_pair(query,candidate):
            pool.append((candidate,row))
    if not pool or len(query)>350:
        return None
    if sum(q==query for q,_ in pool)>1:
        return None
    if sum(q==query for q,_ in pool)==1:
        return next(row for q,row in pool if q==query),'alias',1.0
    if settings.ADVISOR_RETRIEVAL=='lexical':
        return None
    try:
        corpus = vectors(settings.ADVISOR_EMBEDDING_MODEL,tuple(q for q,_ in pool))
        vec = embed([query])[0]
        ranked = sorted(((sum(a*b for a,b in zip(vec,v)),row) for v,(_,row) in zip(corpus,pool)),
                        key=lambda pair: -pair[0])
    except Exception:
        logging.getLogger(__name__).warning('FAQ embeddings unavailable',exc_info=True)
        return None
    score, best = ranked[0]
    if score < 0.78 or any(score-s < 0.045 and r.reference!=best.reference for s,r in ranked[1:]):
        return None
    return best,'semantic',round(score,4)


def knowledge_reply(text,state):
    if (DYNAMIC.search(canonical(text)) or detect(text) in ('price_lookup','stock_lookup')
            or len(text)>2000 or '\x00' in text):
        return None
    sheet = state.get('sheet',{})
    can_clarify = not (sheet.get('ngan_sach') or sheet.get('muc_dich') or state.get('recommended'))
    support = SupportCase.objects.filter(approved=True).exclude(reference='').exclude(
        intent__in=['price_lookup','stock_lookup','build_pc']).order_by('pk')
    candidates = [(s.question,s) for s in support if not DYNAMIC.search(canonical(s.question))
                  and not VOLATILE.search(s.reference) and (can_clarify or s.intent!='clarification')]
    if can_clarify:
        reviews = AdvisorReview.objects.in_bulk()
        for group in GROUPS.values():
            chosen = resolve([reviews[i] for i in group if i in reviews])
            if chosen and not VOLATILE.search(chosen.reference):
                candidates.append((CLARIFICATIONS[chosen.pk],chosen))
    match = match_question(text,candidates)
    if not match:
        return None
    row,method,score = match
    intent = getattr(row,'intent','clarification')
    clarify = intent=='clarification'
    result = {'answer':row.reference,'stage':'clarification' if clarify else 'lookup',
              'intent':intent,'requirements':sheet,'products':[],'checks':[], 'can_add_to_cart':False,
              'knowledge':{'method':method,'score':score},'latency_ms':0}
    if isinstance(row,SupportCase):
        result['support_id']=row.pk
    else:
        result['review_id']=row.pk
    return result, {**state,'questions':[row.reference]} if clarify else dict(state)


def apply_clarification(text,result,state):
    # Preserve the budget, purpose and other fields extracted by the pipeline.
    if result.get('stage')!='clarification' or result.get('intent')!='clarification':
        return
    rows = AdvisorReview.objects.filter(pk__in=[i for i,q in CLARIFICATIONS.items() if key(q) not in GROUPS]).exclude(reference='')
    match = match_question(text,[(CLARIFICATIONS[r.pk],r) for r in rows if not VOLATILE.search(r.reference)])
    if match:
        row,method,score=match
        sheet=state.get('sheet',{})
        lines=row.reference.splitlines()
        if sheet.get('ngan_sach'):
            lines=[line for line in lines if not fold(line).startswith('• ngan sach')]
        if sheet.get('muc_dich'):
            lines=[line for line in lines if not fold(line).startswith('• muc dich')]
        answer='\n'.join(lines).strip()
        if answer:
            result.update(answer=answer,review_id=row.pk,knowledge={'method':method,'score':score},
                          questions=[answer])
            state['questions']=[answer]
