"""Keep benchmark annotations separate from customer-facing clarification replies."""
import json
import unicodedata
from pathlib import Path

from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .models import AdvisorReview
from .support_cases import redact


def key(text):
    return ' '.join(unicodedata.normalize('NFC', text).casefold().split()).rstrip(' ?!.')


INDEX = json.loads(Path(__file__).with_name('review_index.json').read_text(encoding='utf8'))
GROUPS = {}
for case_id, question in INDEX.items():
    if question:
        GROUPS.setdefault(key(question), []).append(case_id)


def resolve(rows):
    answers = {r.reference.strip() for r in rows if r.reference.strip()}
    preferred = next((r for r in rows if r.preferred and r.reference.strip()), None)
    if preferred:
        return preferred
    if len(answers)==1:
        return next(r for r in rows if r.reference.strip())


def clarification_reply(text, state):
    ids = GROUPS.get(key(text))
    sheet = state.get('sheet', {})
    if not ids or sheet.get('ngan_sach') or sheet.get('muc_dich') or state.get('recommended'):
        return None
    chosen = resolve(list(AdvisorReview.objects.filter(pk__in=ids)))
    if not chosen:
        return None
    return {'stage':'clarification', 'intent':'clarification', 'answer':chosen.reference,
            'products':[], 'checks':[], 'requirements':sheet, 'can_add_to_cart':False,
            'review_id':chosen.pk, 'latency_ms':0}, {**state, 'questions':[chosen.reference]}


@never_cache
@require_http_methods(['GET','POST'])
def advisor_reviews(request):
    if not request.user.is_staff:
        return JsonResponse({'message':'Cần đăng nhập tài khoản nhân viên.'},status=403)
    if request.method=='POST':
        try:
            payload = json.loads(request.body)
            if not isinstance(payload,dict):
                raise ValueError
            items = payload.get('items')
            importing = payload.get('import_local') is True
            if not isinstance(items,list) or not 1<=len(items)<= (180 if importing else 1):
                raise ValueError
            with transaction.atomic():
                for item in items:
                    if not isinstance(item,dict):
                        raise ValueError
                    ident = item.get('id')
                    ref = item.get('reference')
                    ids = item.get('relevant_product_ids',[])
                    if (not isinstance(ident,str) or ident not in INDEX or not isinstance(ref,str)
                            or len(ref)>8000 or '\x00' in ref or not isinstance(ids,list) or len(ids)>1000
                            or any(not isinstance(i,str) or len(i)>128 or '\x00' in i for i in ids)):
                        raise ValueError
                    question = INDEX[ident]
                    group = GROUPS[key(question)] if question else [ident]
                    existing = AdvisorReview.objects.select_for_update().filter(pk__in=group).order_by('pk')
                    obj = next((r for r in existing if r.pk==ident),None)
                    if importing and obj:
                        continue
                    if not importing and item.get('revision',0)!=(obj.revision if obj else 0):
                        return JsonResponse({'message':'Nhãn đã thay đổi. Hãy tải lại trang.'},status=409)
                    if not obj:
                        obj = AdvisorReview(case_id=ident)
                    else:
                        obj.revision += 1
                    obj.reference = redact(ref.strip()) if question else ref.strip()
                    obj.product_ids = list(dict.fromkeys(ids))
                    obj.updated_by = request.user
                    obj.preferred = bool(question and obj.reference and not importing and item.get('preferred') is True)
                    if obj.preferred:
                        existing.exclude(pk=ident).filter(preferred=True).update(preferred=False)
                    obj.save()
        except ValueError:
            return JsonResponse({'message':'Nhãn không hợp lệ. Kiểm tra mã, đáp án và sản phẩm.'},status=400)
    rows = AdvisorReview.objects.in_bulk()
    live, conflicts = [], []
    for group in GROUPS.values():
        matches = [rows[i] for i in group if i in rows and rows[i].reference]
        chosen = resolve(matches)
        if chosen:
            live.append(chosen.pk)
        elif matches:
            conflicts.extend(r.pk for r in matches)
    return JsonResponse({'csrf':get_token(request),'live':live,'conflicts':conflicts,
                         'rows':list(AdvisorReview.objects.values('case_id','reference','product_ids','revision','preferred'))})
