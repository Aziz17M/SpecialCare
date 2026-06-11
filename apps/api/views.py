import datetime

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import AuditLog
from apps.alerts.models import Alert
from apps.children.models import Child
from apps.plans.models import InterventionPlan
from apps.sessions.models import TherapySession

from .permissions import IsCoordinatorOrAdmin, IsPractitioner, api_error
from .serializers import AlertSerializer, ChildSerializer, TherapySessionSerializer


def _log(user, action, target_model='', target_id='', result='SUCCESS', reason='', ip=None):
    AuditLog.objects.create(
        user=user,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        result=result,
        reason=reason,
        ip_address=ip,
    )


# ── Children ───────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_child_list(request):
    user = request.user
    if user.is_practitioner:
        qs = user.assigned_children.prefetch_related('needs').all()
    else:
        qs = Child.objects.prefetch_related('needs', 'assigned_practitioners').all()

    status_filter = request.GET.get('status')
    gov_filter = request.GET.get('governorate')
    if status_filter:
        qs = qs.filter(status=status_filter)
    if gov_filter:
        qs = qs.filter(governorate=gov_filter)

    serializer = ChildSerializer(qs, many=True)
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_child_detail(request, pk):
    try:
        child = Child.objects.get(pk=pk)
    except Child.DoesNotExist:
        return Response({'error': 'NOT_FOUND', 'message': 'Enfant introuvable.'}, status=404)

    user = request.user
    if user.is_practitioner and child not in user.assigned_children.all():
        _log(user, 'ACCESS_DENIED', 'Child', pk, 'FAILURE',
             'Practitioner not assigned', request.META.get('REMOTE_ADDR'))
        return api_error('ACCESS_DENIED', 'Vous n\'êtes pas assigné à cet enfant.')

    _log(user, 'VIEW_CHILD', 'Child', pk, ip=request.META.get('REMOTE_ADDR'))
    return Response(ChildSerializer(child).data)


@api_view(['POST'])
@permission_classes([IsCoordinatorOrAdmin])
def api_child_create(request):
    serializer = ChildSerializer(data=request.data)
    if serializer.is_valid():
        child = serializer.save(created_by=request.user)
        _log(request.user, 'CREATE_CHILD', 'Child', child.pk,
             ip=request.META.get('REMOTE_ADDR'))
        return Response(ChildSerializer(child).data, status=201)
    _log(request.user, 'CREATE_CHILD', 'Child', '', 'FAILURE',
         str(serializer.errors), request.META.get('REMOTE_ADDR'))
    return Response(serializer.errors, status=400)


# ── Sessions ───────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_session_list(request):
    user = request.user
    if user.is_practitioner:
        qs = TherapySession.objects.filter(practitioner=user).select_related('child', 'session_type')
    else:
        qs = TherapySession.objects.select_related('child', 'practitioner', 'session_type').all()

    status_filter = request.GET.get('status')
    if status_filter:
        qs = qs.filter(status=status_filter)

    return Response(TherapySessionSerializer(qs, many=True).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_session_create(request):
    user = request.user
    serializer = TherapySessionSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)

    child = serializer.validated_data.get('child')

    # Practitioners can only create sessions for assigned children
    if user.is_practitioner and child not in user.assigned_children.all():
        _log(user, 'ACCESS_DENIED', 'Child', str(child.pk), 'FAILURE',
             'Practitioner not assigned', request.META.get('REMOTE_ADDR'))
        return api_error('ACCESS_DENIED', 'Vous n\'êtes pas assigné à cet enfant.', status=403)

    if child.status == 'CLOSED':
        _log(user, 'CREATE_SESSION', 'TherapySession', '', 'FAILURE',
             'Child is CLOSED', request.META.get('REMOTE_ADDR'))
        return api_error('CLOSED_CHILD',
                         'Impossible de créer une séance pour un dossier clôturé.',
                         status=400)

    practitioner = user if user.is_practitioner else serializer.validated_data.get('practitioner')
    session = serializer.save(practitioner=practitioner)
    _log(user, 'CREATE_SESSION', 'TherapySession', session.pk,
         ip=request.META.get('REMOTE_ADDR'))
    return Response(TherapySessionSerializer(session).data, status=201)


# ── Alerts ─────────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_alert_list(request):
    user = request.user
    if user.is_practitioner:
        qs = Alert.objects.filter(child__in=user.assigned_children.all())
    else:
        qs = Alert.objects.all()

    unread = request.GET.get('unread')
    if unread:
        qs = qs.filter(is_read=False)

    return Response(AlertSerializer(qs, many=True).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_alert_mark_read(request, pk):
    try:
        alert = Alert.objects.get(pk=pk)
    except Alert.DoesNotExist:
        return Response({'error': 'NOT_FOUND'}, status=404)
    alert.is_read = True
    alert.save(update_fields=['is_read'])
    return Response({'status': 'ok'})


# ── Dashboard KPIs ─────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsCoordinatorOrAdmin])
def api_dashboard_kpis(request):
    today = datetime.date.today()
    data = {
        'total_children': Child.objects.count(),
        'active_children': Child.objects.exclude(status__in=['CLOSED', 'SUSPENDED']).count(),
        'unread_alerts': Alert.objects.filter(is_read=False).count(),
        'high_alerts': Alert.objects.filter(is_read=False, severity='HIGH').count(),
        'sessions_this_month': TherapySession.objects.filter(
            session_date__year=today.year,
            session_date__month=today.month,
        ).count(),
        'missed_this_month': TherapySession.objects.filter(
            status='MISSED',
            session_date__year=today.year,
            session_date__month=today.month,
        ).count(),
        'expiring_plans': InterventionPlan.objects.filter(
            status='ACTIVE',
            end_date__lte=today + datetime.timedelta(days=7),
        ).count(),
        'children_by_status': {
            s.value: Child.objects.filter(status=s.value).count()
            for s in Child.Status
        },
    }
    return Response(data)
