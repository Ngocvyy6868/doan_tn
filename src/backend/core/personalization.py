"""First-party shopping activity. Only catalog identifiers are accepted from the storefront."""
import json
from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .advisor.catalog import category
from .models import Customer, CustomerEvent, Order, OrderItem, Product

T = CustomerEvent.Type
WEIGHTS = {T.PRODUCT_VIEW: 2, T.SEARCH: 1, T.CART_ADD: 6, T.VIEW_TIME: 1, T.CATEGORY_VIEW: 1}
CATEGORIES = {'cpu': 'CPU', 'vga': 'VGA', 'ram': 'RAM', 'mainboard': 'Mainboard',
              'ssd': 'SSD', 'nguon': 'Nguồn', 'case': 'Case', 'pc-gaming': 'PC Gaming',
              'monitor': 'Màn hình', 'accessories': 'Phụ kiện', 'laptop': 'Laptop'}
LIMIT = 150


@never_cache
@require_http_methods(['GET', 'PUT', 'POST'])
@transaction.atomic
def activity(request):
    if not request.user.is_authenticated:
        return JsonResponse({'message': 'Cần đăng nhập.'}, status=401)
    customers = Customer.objects
    if request.method != 'GET':
        customers = customers.select_for_update()
    customer = customers.filter(user=request.user).first()
    if not customer:
        return JsonResponse({'message': 'Không có hồ sơ khách hàng.'}, status=403)
    if request.method == 'GET':
        return JsonResponse({'enabled': customer.advisor_personalization, 'csrf_token': get_token(request)})
    invalid = JsonResponse({'message': 'Dữ liệu không hợp lệ.'}, status=400)
    if len(request.body) > 2048:
        return invalid
    try:
        body = json.loads(request.body)
    except (ValueError, UnicodeError):
        return invalid
    if not isinstance(body, dict):
        return invalid
    events = customer.events.filter(type__in=WEIGHTS)
    if request.method == 'PUT':
        if type(body.get('enabled')) is not bool:
            return invalid
        customer.advisor_personalization = body['enabled']
        customer.save(update_fields=['advisor_personalization'])
        if not customer.advisor_personalization:
            events.delete()
        return JsonResponse({'enabled': customer.advisor_personalization})
    if not customer.advisor_personalization:
        return JsonResponse({'enabled': False}, status=403)
    kind = body.get('type')
    if not isinstance(kind, str) or kind not in WEIGHTS:
        return invalid
    if events.filter(created_at__gte=timezone.now()-timedelta(minutes=1)).count() >= 60:
        return JsonResponse({'message': 'Quá nhiều sự kiện.'}, status=429)
    if kind == T.CATEGORY_VIEW:
        label = CATEGORIES.get(str(body.get('category')))
        if not label:
            return invalid
        data = {'category': label}
    else:
        ids = body.get('ids')
        if not isinstance(ids, list) or not 1 <= len(ids) <= (10 if kind in (T.SEARCH, T.CART_ADD) else 1):
            return invalid
        if not all(isinstance(i, str) and 0 < len(i) <= 64 for i in ids):
            return invalid
        products = {p.external_id: p.payload for p in Product.objects.filter(external_id__in=ids)
                    if p.payload.get('active') is not False}
        if len(products) != len(ids):
            return invalid
        data = {'ids': ids}
        label = ', '.join(products[i]['name'] for i in ids)
        if kind == T.VIEW_TIME:
            seconds = body.get('seconds')
            if type(seconds) is not int or not 1 <= seconds <= 1800:
                return invalid
            data['seconds'] = seconds
            label = f'{seconds} giây · {label}'
    customer.events.create(type=kind, data=data, title=f'{T(kind).label} · {label}'[:255])
    old = list(events.values_list('pk', flat=True)[LIMIT:])
    if old:
        events.filter(pk__in=old).delete()
    return JsonResponse({'ok': True})


def interests(customer, catalog):
    """At most one product per group. No customer profile or raw queries go to the LLM."""
    if not customer or not customer.advisor_personalization:
        return []
    since = timezone.now() - timedelta(days=30)
    by_id = {p['id']: p for p in catalog if p['cat'] in
             ('cpu', 'gpu', 'ram', 'mainboard', 'ssd', 'cooler', 'case', 'psu')
             and p['specs'].get('ram_form_factor') != 'SO-DIMM'}
    scores, groups = Counter(), Counter()
    for e in customer.events.filter(type__in=WEIGHTS, created_at__gte=since)[:LIMIT]:
        if e.type == T.CATEGORY_VIEW:
            groups[category(e.data['category'])] += 1
        for key in e.data.get('ids', []):
            points = WEIGHTS[e.type]
            if e.type == T.VIEW_TIME:
                points = min(4, e.data['seconds'] // 15)
            if points:
                scores[key] += points
    bought = OrderItem.objects.filter(order__customer=customer, order__status=Order.Status.DELIVERED,
                                      order__created_at__gte=since).values_list('product_external_id', flat=True)
    for key in bought:
        scores[key] += 2
    for key in scores.keys() & by_id.keys():
        scores[key] += min(2, groups[by_id[key]['cat']])
    picks = {}
    for key, score in scores.most_common():
        if key in by_id and score >= 1:
            picks.setdefault(by_id[key]['cat'], key)
    return list(picks.values())[:3]
