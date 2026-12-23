import json
from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .models import ChatFeedback, ChatMessage, SupportCase
from .support_cases import normalize, redact


def error(text,status=400):
    return JsonResponse({'message':text},status=status)


def read(request):
    try:
        value=json.loads(request.body)
        return value if isinstance(value,dict) else {}
    except ValueError:
        return {}


@require_http_methods(['POST'])
@transaction.atomic
def vote(request):
    if not request.user.is_authenticated:
        return error('Cần đăng nhập.',401)
    data=read(request)
    helpful=data.get('helpful')
    note=data.get('note','')
    ident=data.get('message_id')
    if (type(helpful)!=bool or type(ident)!=int or not 0<ident<2**63 or
            not isinstance(note,str) or len(note)>500 or '\x00' in note):
        return error('Phản hồi không hợp lệ.')
    answer=ChatMessage.objects.select_for_update().filter(pk=ident,session__user=request.user,role='assistant').first()
    if not answer:
        return error('Không tìm thấy câu trả lời.',404)
    question=ChatMessage.objects.filter(session_id=answer.session_id,role='user',pk__lt=answer.pk).last()
    if not question:
        return error('Thiếu câu hỏi.',404)
    feedback,created=ChatFeedback.objects.get_or_create(answer=answer,defaults={'question':question,'helpful':helpful})
    note='' if helpful else redact(note.strip())
    if created or (feedback.helpful,feedback.note)!=(helpful,note):
        feedback.helpful,feedback.note=helpful,note
        feedback.resolved_at=feedback.resolved_by=feedback.correction=None
        if not created:
            feedback.revision+=1
        feedback.save()
    return JsonResponse({'helpful':helpful,'note':note})


@never_cache
@require_http_methods(['GET','POST'])
def feedback_admin(request):
    if not request.user.is_staff:
        return error('Chỉ dành cho nhân viên.',403)
    if request.method=='POST':
        data=read(request)
        ident=data.get('id')
        action=data.get('action')
        if type(ident)!=int or not 0<ident<2**63 or action not in ('close','publish'):
            return error('Yêu cầu không hợp lệ.')
        with transaction.atomic():
            vote=ChatFeedback.objects.select_for_update().filter(pk=ident,helpful=False,resolved_at=None).first()
            if not vote or vote.revision!=data.get('revision'):
                return error('Phản hồi đã thay đổi. Vui lòng tải lại.',409)
            if action=='publish':
                try:
                    row=normalize({'question':data.get('question'),'reference':data.get('reference'),
                                   'source':'history','intent':data.get('intent','other')})
                except ValueError as exc:
                    return error(str(exc))
                if not row['approved']:
                    return error('Cần nhập đáp án đã kiểm tra.')
                case,created=SupportCase.objects.select_for_update().get_or_create(
                    fingerprint=row['fingerprint'],defaults={**row,'updated_by':request.user})
                if not created and (case.reference!=row['reference'] or case.intent!=row['intent'] or not case.approved):
                    if data.get('replace_version')!=case.updated_at.isoformat():
                        return JsonResponse({'message':'Câu hỏi đã tồn tại. Kiểm tra trước khi thay thế.',
                                             'previous':case.reference,'version':case.updated_at.isoformat()},status=409)
                    case.intent,case.reference,case.approved=row['intent'],row['reference'],True
                    case.updated_by=request.user
                    case.save()
                vote.correction=case
            vote.resolved_by=request.user
            vote.resolved_at=timezone.now()
            vote.save()
        return JsonResponse({'saved':True})
    mode=request.GET.get('status','pending')
    try:
        page=max(1,int(request.GET.get('page','1')))
    except ValueError:
        return error('Trang không hợp lệ.')
    qs=ChatFeedback.objects.select_related('question','answer','correction').order_by('-updated_at','-pk')
    counts={'positive':qs.filter(helpful=True).count(),'pending':qs.filter(helpful=False,resolved_at=None).count(),
            'closed':qs.filter(helpful=False,resolved_at__isnull=False).count()}
    if mode not in counts:
        return error('Bộ lọc không hợp lệ.')
    page=min(page,max(1,(counts[mode]+9)//10))
    qs=qs.filter(helpful=True) if mode=='positive' else qs.filter(helpful=False,resolved_at__isnull=mode=='pending')
    rows=[dict(id=r.pk,revision=r.revision,question=redact(r.question.text),answer=redact(r.answer.text),
               note=r.note,updated=r.updated_at,intent=r.answer.data.get('intent','other'),
               method=r.answer.data.get('knowledge',{}).get('method'),
               correction=r.correction.reference if r.correction else None) for r in qs[(page-1)*10:page*10]]
    return JsonResponse({'results':rows,'counts':counts,'page':page,'csrf':get_token(request)})
