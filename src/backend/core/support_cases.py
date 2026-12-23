import csv
import hashlib
import io
import json
import re
import unicodedata

from django.db import transaction, IntegrityError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .models import ChatMessage, SupportCase

INTENTS = ('product_lookup', 'price_lookup', 'stock_lookup', 'build_pc', 'clarification',
           'compare', 'compatibility', 'upgrade', 'out_of_scope', 'other')


def redact(value):
    text = re.sub(r'[\w.+-]+@[\w.-]+\.\w+', '[email]', value)
    return re.sub(r'(?<!\d)(?:\+?84|0)[35789](?:[ .-]?\d){8}(?!\d)', '[SĐT]', text)


def normalize(item):
    if not isinstance(item, dict):
        raise ValueError('Dữ liệu không hợp lệ.')
    row = {}
    for key, limit in [('question', 2000), ('reference', 8000), ('intent', 32), ('source', 32)]:
        value = item.get(key, '')
        if not isinstance(value, str) or len(value) > limit or '\x00' in value:
            raise ValueError(f'Trường {key} không hợp lệ hoặc vượt {limit} ký tự.')
        row[key] = redact(unicodedata.normalize('NFC', value.strip()))
    if not row['question']:
        raise ValueError('Thiếu câu hỏi.')
    row['intent'] = row['intent'] or 'other'
    if row['intent'] not in INTENTS:
        raise ValueError('Ý định không hợp lệ.')
    if row['source'] not in ('manual','legacy','sheet','history','example'):
        raise ValueError('Nguồn không hợp lệ.')
    key = ' '.join(row['question'].casefold().split()).rstrip(' ?!.')
    if not key:
        raise ValueError('Thiếu nội dung câu hỏi.')
    row['fingerprint'] = hashlib.sha256(key.encode()).hexdigest()
    row['approved'] = bool(row['reference'])
    return row


def parse_sheet(text, mode='auto'):
    if not isinstance(text, str) or len(text) > 500000 or not text.strip():
        raise ValueError('Dán dữ liệu hoặc chọn tệp tối đa 500.000 ký tự.')
    text = text.lstrip('\ufeff').strip('\r\n')
    header = text.splitlines()[0]
    delimiter = '\t' if '\t' in header else ';' if ';' in header and ',' not in header else ','
    if mode == 'paste':
        delimiter = '\t'
    reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
    rows = []
    for cells in reader:
        if not any(c.strip() for c in cells):
            continue
        if not rows and cells[0].strip().casefold() in ('question','câu hỏi','user_input'):
            continue
        if len(cells)>3:
            raise ValueError(f'Dòng {reader.line_num} có quá 3 cột. Kiểm tra dấu phân cách.')
        q, a, intent = (cells+['',''])[:3]
        try:
            rows.append(normalize(dict(question=q,reference=a,intent=intent,source='sheet')))
        except ValueError as exc:
            raise ValueError(f'Dòng {reader.line_num} — {exc}') from exc
        if len(rows)>500:
            raise ValueError('Mỗi lần nhập tối đa 500 câu.')
    if not rows:
        raise ValueError('Không có câu hỏi.')
    return rows


@never_cache
@require_http_methods(['GET','POST'])
def support_cases(request):
    if not request.user.is_staff:
        return JsonResponse({'message':'Cần đăng nhập tài khoản nhân viên.'},status=403)
    if request.method=='GET':
        if 'history' in request.GET:
            messages = ChatMessage.objects.filter(role='user', text__icontains=request.GET['history'][:100])
            return JsonResponse({'results':[{'id':m.pk,'question':redact(m.text),'created':m.created_at}
                                            for m in messages.order_by('-id')[:50]]})
        return JsonResponse({'csrf':get_token(request),'intents':INTENTS,
                             'results':list(SupportCase.objects.order_by('-updated_at').values(
                                 'id','question','reference','source','intent','approved','updated_at'))})
    try:
        data = json.loads(request.body)
        if not isinstance(data,dict):
            raise ValueError('Dữ liệu không hợp lệ.')
        if 'sheet' in data:
            rows = parse_sheet(data['sheet'], data.get('mode'))
            seen = set(SupportCase.objects.values_list('fingerprint',flat=True))
            for row in rows:
                key = row.pop('fingerprint')
                row['duplicate'] = key in seen
                seen.add(key)
            return JsonResponse({'results':rows})
        items = data.get('items')
        if not isinstance(items,list) or not 1 <= len(items) <= 500:
            raise ValueError('Chọn từ 1 đến 500 câu.')
        rows = [normalize(item) for item in items]
        count = 0
        with transaction.atomic():
            if 'id' in data:
                if type(data['id']) is not int or len(rows)!=1:
                    raise ValueError('Mã không hợp lệ.')
                obj = SupportCase.objects.select_for_update().get(pk=data['id'])
                if obj.updated_at.isoformat(timespec='milliseconds').replace('+00:00','Z') != data.get('updated_at'):
                    return JsonResponse({'message':'Dữ liệu đã thay đổi. Hãy tải lại.'},status=409)
                row = rows[0]
                for key,value in row.items():
                    setattr(obj,key,value)
                obj.updated_by = request.user
                obj.save()
                count = 1
            else:
                for row in rows:
                    _, created = SupportCase.objects.get_or_create(fingerprint=row['fingerprint'],
                        defaults={**row,'updated_by':request.user})
                    count += created
        return JsonResponse({'saved':count,'skipped':len(rows)-count})
    except (ValueError,csv.Error) as exc:
        return JsonResponse({'message':str(exc)},status=400)
    except (IntegrityError,SupportCase.DoesNotExist):
        return JsonResponse({'message':'Câu hỏi đã tồn tại hoặc không còn khả dụng.'},status=409)
