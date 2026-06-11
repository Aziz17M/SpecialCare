from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from .models import Alert


@login_required
def alert_list(request):
    user = request.user
    if user.is_practitioner:
        qs = Alert.objects.filter(
            child__in=user.assigned_children.all()
        ).select_related('child')
    else:
        qs = Alert.objects.select_related('child').all()

    severity_filter = request.GET.get('severity', '')
    type_filter = request.GET.get('type', '')
    unread_only = request.GET.get('unread', '')

    if severity_filter:
        qs = qs.filter(severity=severity_filter)
    if type_filter:
        qs = qs.filter(alert_type=type_filter)
    if unread_only:
        qs = qs.filter(is_read=False)

    return render(request, 'alerts/list.html', {
        'alerts': qs,
        'severity_choices': Alert.Severity.choices,
        'type_choices': Alert.AlertType.choices,
        'filters': {
            'severity': severity_filter,
            'type': type_filter,
            'unread': unread_only,
        },
    })


@login_required
def alert_mark_read(request, pk):
    alert = get_object_or_404(Alert, pk=pk)
    alert.is_read = True
    alert.save(update_fields=['is_read'])
    return redirect('alerts:list')


@login_required
def alert_mark_all_read(request):
    user = request.user
    if user.is_practitioner:
        Alert.objects.filter(
            child__in=user.assigned_children.all(), is_read=False
        ).update(is_read=True)
    else:
        Alert.objects.filter(is_read=False).update(is_read=True)
    return redirect('alerts:list')
