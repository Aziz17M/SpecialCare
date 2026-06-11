from django import template
from apps.alerts.models import Alert

register = template.Library()


@register.filter
def unread_alerts_count(user):
    """Return unread alert count for the given user."""
    if not user or not user.is_authenticated:
        return 0
    if user.is_practitioner:
        return Alert.objects.filter(
            child__in=user.assigned_children.all(), is_read=False
        ).count()
    return Alert.objects.filter(is_read=False).count()
