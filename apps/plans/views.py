from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.accounts.permissions import coordinator_required
from .models import InterventionPlan


def _log(request, action, target_id='', result='SUCCESS', reason=''):
    AuditLog.objects.create(
        user=request.user,
        action=action,
        target_model='InterventionPlan',
        target_id=str(target_id),
        result=result,
        reason=reason,
        ip_address=request.META.get('REMOTE_ADDR'),
    )


@login_required
def plan_list(request):
    user = request.user
    if user.is_practitioner:
        plans = InterventionPlan.objects.filter(
            child__in=user.assigned_children.all()
        ).select_related('child', 'created_by')
    else:
        plans = InterventionPlan.objects.select_related(
            'child', 'created_by', 'validated_by'
        ).all()
    return render(request, 'plans/list.html', {'plans': plans})


@login_required
@coordinator_required
def plan_create(request):
    from apps.plans.forms import InterventionPlanForm
    if request.method == 'POST':
        form = InterventionPlanForm(request.POST)
        if form.is_valid():
            plan = form.save(commit=False)
            plan.created_by = request.user
            plan.status = InterventionPlan.Status.DRAFT
            plan.save()
            _log(request, 'CREATE_PLAN', plan.pk)
            messages.success(request, 'Plan d\'intervention créé (brouillon).')
            return redirect('plans:detail', pk=plan.pk)
        else:
            _log(request, 'CREATE_PLAN', '', 'FAILURE', str(form.errors.as_text()))
    else:
        form = InterventionPlanForm()
    return render(request, 'plans/form.html', {'form': form, 'action': 'Créer'})


@login_required
def plan_detail(request, pk):
    plan = get_object_or_404(InterventionPlan, pk=pk)
    user = request.user
    # practitioners can only see plans for their assigned children
    if user.is_practitioner and plan.child not in user.assigned_children.all():
        raise PermissionDenied
    return render(request, 'plans/detail.html', {'plan': plan})


@login_required
@coordinator_required
def plan_validate(request, pk):
    if request.method != 'POST':
        return redirect('plans:detail', pk=pk)

    plan = get_object_or_404(InterventionPlan, pk=pk)
    if plan.status != InterventionPlan.Status.DRAFT:
        messages.warning(request, 'Ce plan ne peut pas être validé dans son état actuel.')
        return redirect('plans:detail', pk=pk)

    plan.status = InterventionPlan.Status.VALIDATED
    plan.validated_by = request.user
    plan.validated_at = timezone.now()
    plan.save()
    _log(request, 'VALIDATE_PLAN', pk)

    # notify assigned practitioners via in-app alert
    from apps.alerts.services import notify_practitioners_plan_validated
    notify_practitioners_plan_validated(plan)

    messages.success(request, 'Plan validé. Les praticiens assignés ont été notifiés.')
    return redirect('plans:detail', pk=pk)


@login_required
@coordinator_required
def coordinator_meeting(request):
    """
    FAILURE 2C: Coordinator coordination meeting view.
    Selects child + practitioners + date, creates coordination alerts.
    """
    from apps.children.models import Child
    from apps.alerts.models import Alert

    if request.method == 'POST':
        child_id = request.POST.get('child_id')
        meeting_date = request.POST.get('meeting_date')
        child = get_object_or_404(Child, pk=child_id)

        practitioners = child.assigned_practitioners.all()
        if not practitioners.exists():
            messages.error(request, 'Aucun praticien assigné à cet enfant.')
            children = Child.objects.exclude(status='CLOSED')
            return render(request, 'plans/meeting.html', {'children': children, 'selected_child': child})

        for practitioner in practitioners:
            Alert.objects.create(
                child=child,
                alert_type=Alert.AlertType.VALIDATION_REQUIRED,
                severity=Alert.Severity.MEDIUM,
                message=(
                    f'Réunion de coordination planifiée le {meeting_date} '
                    f'pour {child}. Votre présence est requise.'
                ),
                triggered_by=request.user.email,
            )

        _log(request, 'COORDINATION_MEETING', child.pk,
             reason=f'Meeting {meeting_date}, {practitioners.count()} praticiens notifiés')
        messages.success(request,
            f'Réunion créée. {practitioners.count()} praticien(s) notifié(s).')
        return redirect('plans:list')

    children = Child.objects.exclude(status='CLOSED')
    return render(request, 'plans/meeting.html', {'children': children})
