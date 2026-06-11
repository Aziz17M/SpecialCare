import uuid
from django.db import models


class Alert(models.Model):
    class AlertType(models.TextChoices):
        MISSED_SESSIONS = 'MISSED_SESSIONS', 'Séances manquées'
        PLAN_EXPIRING = 'PLAN_EXPIRING', 'Plan expirant'
        UNAUTHORIZED_ACCESS = 'UNAUTHORIZED_ACCESS', 'Accès non autorisé'
        VALIDATION_REQUIRED = 'VALIDATION_REQUIRED', 'Validation requise'
        INACTIVITY = 'INACTIVITY', 'Inactivité'

    class Severity(models.TextChoices):
        LOW = 'LOW', 'Faible'
        MEDIUM = 'MEDIUM', 'Moyen'
        HIGH = 'HIGH', 'Élevé'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    child = models.ForeignKey(
        'children.Child', on_delete=models.CASCADE, related_name='alerts'
    )
    alert_type = models.CharField(max_length=25, choices=AlertType.choices)
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MEDIUM)
    message = models.TextField()
    triggered_by = models.CharField(max_length=100, default='system')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Alerte'
        verbose_name_plural = 'Alertes'
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_severity_display()}] {self.get_alert_type_display()} — {self.child}"
