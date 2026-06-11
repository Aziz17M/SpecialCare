"""
Alert service functions called from views (real-time checks).
Separate from engine.py which is used by the management command.
"""
from apps.alerts.models import Alert


def check_missed_sessions_alert(child_id):
    """
    Check last 5 sessions for this child.
    If 2+ consecutive sessions are MISSED → create HIGH alert (no duplicates).
    Called immediately after marking a session MISSED.
    """
    from apps.sessions.models import TherapySession
    from apps.children.models import Child

    try:
        child = Child.objects.get(pk=child_id)
    except Child.DoesNotExist:
        return

    last_five = (
        TherapySession.objects
        .filter(child=child)
        .order_by('-session_date')[:5]
    )

    consecutive_missed = 0
    for session in last_five:
        if session.status == 'MISSED':
            consecutive_missed += 1
        else:
            break  # stop at first non-missed

    if consecutive_missed >= 2:
        # avoid duplicate unread alert
        exists = Alert.objects.filter(
            child=child,
            alert_type=Alert.AlertType.MISSED_SESSIONS,
            is_read=False,
        ).exists()
        if not exists:
            Alert.objects.create(
                child=child,
                alert_type=Alert.AlertType.MISSED_SESSIONS,
                severity=Alert.Severity.HIGH,
                message=(
                    f'2 séances consécutives manquées pour {child}. '
                    f'Intervention requise.'
                ),
                triggered_by='system',
            )


def check_plan_expiring_alert():
    """
    Find ACTIVE plans expiring within 7 days → create MEDIUM alert.
    Idempotent: skips if unread alert already exists for same child+type.
    Called by management command check_alerts.
    """
    from datetime import timedelta
    from django.utils import timezone
    from apps.plans.models import InterventionPlan

    cutoff = timezone.now().date() + timedelta(days=7)
    expiring = InterventionPlan.objects.filter(
        status='ACTIVE',
        end_date__lte=cutoff,
    ).select_related('child')

    created = 0
    for plan in expiring:
        exists = Alert.objects.filter(
            child=plan.child,
            alert_type=Alert.AlertType.PLAN_EXPIRING,
            is_read=False,
        ).exists()
        if not exists:
            Alert.objects.create(
                child=plan.child,
                alert_type=Alert.AlertType.PLAN_EXPIRING,
                severity=Alert.Severity.MEDIUM,
                message=(
                    f'Le plan d\'intervention de {plan.child} '
                    f'expire le {plan.end_date}.'
                ),
                triggered_by='system',
            )
            created += 1
    return created


def notify_practitioner_assigned(child, practitioner, assigned_by):
    """
    Create an in-app alert for a practitioner when they are newly assigned to a child.
    Idempotent: skips if an unread assignment alert already exists for same child+practitioner.
    """
    exists = Alert.objects.filter(
        child=child,
        alert_type=Alert.AlertType.VALIDATION_REQUIRED,
        is_read=False,
        triggered_by=str(assigned_by),
        message__contains=str(practitioner),
    ).exists()
    if not exists:
        Alert.objects.create(
            child=child,
            alert_type=Alert.AlertType.VALIDATION_REQUIRED,
            severity=Alert.Severity.MEDIUM,
            message=(
                f'Vous avez été assigné(e) à l\'enfant {child} '
                f'par {assigned_by}. Veuillez consulter son dossier.'
            ),
            triggered_by=str(assigned_by),
        )


def notify_practitioners_plan_validated(plan):
    """
    Create an in-app VALIDATION_REQUIRED alert for all practitioners
    assigned to the child when a plan is validated.
    """
    child = plan.child
    for practitioner in child.assigned_practitioners.all():
        Alert.objects.create(
            child=child,
            alert_type=Alert.AlertType.VALIDATION_REQUIRED,
            severity=Alert.Severity.MEDIUM,
            message=(
                f'Le plan d\'intervention de {child} a été validé par '
                f'{plan.validated_by}. Veuillez en prendre connaissance.'
            ),
            triggered_by=str(plan.validated_by),
        )
