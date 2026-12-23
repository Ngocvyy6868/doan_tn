import json
import logging
import time
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_http_methods

from . import crm
from .advisor.catalog import adapt, available
from .advisor.pipeline import respond
from .knowledge import knowledge_reply, apply_clarification
from .farewell import farewell, is_thanks
from .chat_service import ChatUnavailable, generate
from .models import ChatMessage, ChatSession, Product, FlashSale
from .personalization import interests

logger = logging.getLogger(__name__)


def current_session(request):
    session_id = request.session.get('advisor_session_id')
    return ChatSession.objects.filter(pk=session_id, user=request.user, active=True).first() if session_id else None


def serialize_message(message):
    item = {**message.data, 'role': message.role, 'text': message.text}
    if message.role == 'assistant':
        item['message_id'] = message.pk
        feedback = getattr(message,'feedback',None)
        if feedback:
            item.update(helpful=feedback.helpful,note=feedback.note)
    return item


@require_http_methods(['GET', 'POST', 'DELETE'])
def chat(request):
    if not request.user.is_authenticated:
        return JsonResponse({'message': 'Vui lòng đăng nhập để dùng chatbot.'}, status=401)
    session = current_session(request)
    lock_key = f'advisor-lock:{request.user.pk}'
    if request.method == 'GET':
        processing = bool(cache.get(lock_key))
        history = list(session.messages.select_related('feedback').order_by('-id')[:12])[::-1] if session else []
        return JsonResponse({'csrf_token': get_token(request),
                             'processing': processing,
                             'history': [serialize_message(m) for m in history],
                             'requirements': session.state.get('sheet', {}) if session else {}})
    if request.method == 'DELETE':
        if session:
            session.active = False
            session.save(update_fields=['active', 'updated_at'])
            cache.delete(f'advisor-state:{session.pk}')
        request.session.pop('advisor_session_id', None)
        request.session.pop('chat_history', None)
        return JsonResponse({'ok': True})
    if len(request.body) > 12000:
        return JsonResponse({'message': 'Nội dung quá dài.'}, status=400)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get('message'), str) or not 1 <= len(data['message'].strip()) <= 2000:
        return JsonResponse({'message': 'Câu hỏi cần từ 1 đến 2000 ký tự.'}, status=400)
    selected = data.get('product_ids', [])
    swap = data.get('swap', False)
    if not isinstance(swap, bool) or (swap and len(selected) != 1):
        return JsonResponse({'message': 'Yêu cầu đổi linh kiện không hợp lệ.'}, status=400)
    if not isinstance(selected, list) or len(selected) > 10 or any(not isinstance(i, str) or len(i) > 64 for i in selected) or len(set(selected)) != len(selected):
        return JsonResponse({'message': 'Danh sách sản phẩm không hợp lệ.'}, status=400)
    if not cache.add(lock_key, True, timeout=180):
        return JsonResponse({'message': 'Đang xử lý yêu cầu trước. Vui lòng chờ.'}, status=409)
    try:
        rate_key = f'chat-rate:{request.user.pk}'
        cache.add(rate_key, 0, timeout=60)
        if cache.incr(rate_key) > 5:
            return JsonResponse({'message': 'Bạn gửi quá nhanh. Vui lòng chờ một phút.'}, status=429)
        catalog = [adapt(p) for p in Product.objects.select_related('category').defer('embedding').order_by('id')]
        catalog = [p for p in catalog if available(p)]
        if any(i not in {p['id'] for p in catalog} for i in selected):
            return JsonResponse({'message': 'Sản phẩm đã chọn không còn khả dụng.'}, status=400)
        if not session:
            ChatSession.objects.filter(user=request.user, active=True).update(active=False)
            session = ChatSession.objects.create(user=request.user)
            request.session['advisor_session_id'] = session.pk
            crm.record(crm.customer_of(request.user), crm.Type.CHAT_STARTED,
                       {'session_id': session.pk, 'message': data['message'].strip()[:300]}, source=crm.Source.CUSTOMER)
        closing = not swap and is_thanks(data['message'])
        recent = session.messages.order_by('-id')
        if closing:
            recent = recent.select_related('feedback')
        recent = list(recent[:12])[::-1]
        history = [{'role': m.role, 'text': m.text} for m in recent]
        # Database is durable source; cache speeds state reads and recovers after Redis eviction.
        state = cache.get(f'advisor-state:{session.pk}') or session.state
        try:
            preferences = [] if swap or closing else interests(crm.customer_of(request.user), catalog)
            started = time.monotonic()
            reviewed = None
            if closing:
                invite = any(m.role == 'assistant' and m.data.get('stage') != 'farewell'
                             and not getattr(m, 'feedback', None)
                             for m in recent)
                reviewed = farewell(state, invite)
            elif not swap and not selected and '\n' not in data['message'].strip():
                reviewed = knowledge_reply(data['message'], state)
            result, next_state = reviewed or respond(data['message'].strip(), history, catalog, selected, state,
                                                     generate, swap=swap, preferences=preferences)
            if not reviewed and not swap and not selected:
                apply_clarification(data['message'],result,next_state)
            result['latency_ms'] = round((time.monotonic()-started)*1000)
        except ChatUnavailable as exc:
            return JsonResponse({'message': str(exc)}, status=503)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.exception('Local advisor dependency failed')
            return JsonResponse({'message': 'Truy xuất cục bộ chưa sẵn sàng. Kiểm tra model và chỉ mục sản phẩm.'}, status=503)
        with transaction.atomic():
            session.state = next_state
            session.save(update_fields=['state', 'updated_at'])
            ChatMessage.objects.create(session=session, role='user', text=data['message'].strip())
            answer = ChatMessage.objects.create(session=session, role='assistant', text=result['answer'],
                                       data=result, latency_ms=result['latency_ms'])
        result['message_id'] = answer.pk
        cache.set(f'advisor-state:{session.pk}', next_state, timeout=86400)
        # Keep the activity hints out of persisted conversations and subsequent extraction prompts.
        if preferences and result.get('stage') in ('clarification', 'recommendation'):
            sheet = result['requirements']
            limit = sheet.get('ngan_sach')
            pool = result['products'] if result['stage'] == 'recommendation' else catalog
            eligible = {p['id']:p for p in pool if (not limit or p['price'] <= limit)
                     and (p['cat'] != 'cpu' or sheet.get('hang_cpu') in
                          (None, 'tuy_shop', (p.get('brand') or '').lower()))}
            if not sheet.get('yeu_cau_khac') and not selected:
                def add_cards(prefix, ids):
                    cards = [{'id': k, 'name': eligible[k]['name'], 'img': eligible[k].get('img')}
                             for k in ids if k in eligible][:2]
                    result[prefix + '_products'] = cards
                    result[prefix + '_names'] = [card['name'] for card in cards]

                if any(k in eligible for k in preferences):
                    add_cards('interest', preferences)
                if result['stage'] == 'clarification':
                    now = timezone.now()
                    sales = dict.fromkeys(FlashSale.objects.filter(
                        active=True, starts_at__lte=now, ends_at__gt=now, sold__lt=F('quantity')
                    ).order_by('ends_at','pk').values_list('product_external_id',flat=True))
                    ordered = dict.fromkeys([k for k in preferences if k in sales] + list(sales))
                    add_cards('promotion', ordered)
        return JsonResponse(result)
    finally:
        cache.delete(lock_key)
