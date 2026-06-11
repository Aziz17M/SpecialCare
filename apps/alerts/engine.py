"""
Alert engine — checks for conditions and creates Alert records.
Call run_all_checks() from a management command or scheduled task.
"""
from django.utils import timezone
from datetime import timedelta


def check_missed_sessions():
    """Flag children with 2+ missed sessions in the last 30 days."""
    from apps.children.models import Child
    from apps.sessions.models import TherapySession
    from .models import Alert

    cutoff = timezone.now().date() - timedelta(days=30)
    for child in Child.objects.exclude(status__in=['CLOSED', 'SUSPENDED']):
        missed = TherapySession.objects.filter(
            child=child, status='MISSED', session_date__gte=cutoff
        ).count()
        if missed >= 2:
            Alert.objects.get_or_create(
                child=child,
                alert_type=Alert.AlertType.MISSED_SESSIONS,
                is_read=False,
                defaults={
                    'severity': Alert.Severity.HIGH,
                    'message': f'{child} a {missed} séances manquées dans les 30 derniers jours.',
                    'triggered_by': 'system',
                }
            )


def check_expiring_plans():
    """Flag plans expiring within 14 days."""
    from apps.plans.models import InterventionPlan
    from .models import Alert

    soon = timezone.now().date() + timedelta(days=14)
    expiring = InterventionPlan.objects.filter(
        status='ACTIVE', end_date__lte=soon
    )
    for plan in expiring:
        Alert.objects.get_or_create(
            child=plan.child,
            alert_type=Alert.AlertType.PLAN_EXPIRING,
            is_read=False,
            defaults={
                'severity': Alert.Severity.MEDIUM,
                'message': f'Le plan d\'intervention de {plan.child} expire le {plan.end_date}.',
                'triggered_by': 'system',
            }
        )


def check_inactivity():
    """Flag children with no sessions in the last 60 days."""
    from apps.children.models import Child
    from apps.sessions.models import TherapySession
    from .models import Alert

    cutoff = timezone.now().date() - timedelta(days=60)
    for child in Child.objects.filter(status='IN_FOLLOW_UP'):
        has_recent = TherapySession.objects.filter(
            child=child, session_date__gte=cutoff
        ).exists()
        if not has_recent:
            Alert.objects.get_or_create(
                child=child,
                alert_type=Alert.AlertType.INACTIVITY,
                is_read=False,
                defaults={
                    'severity': Alert.Severity.MEDIUM,
                    'message': f'{child} n\'a pas eu de séance depuis plus de 60 jours.',
                    'triggered_by': 'system',
                }
            )


def run_all_checks():
    check_missed_sessions()
    check_expiring_plans()
    check_inactivity()
