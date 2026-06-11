import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrateur'
        COORDINATOR = 'COORDINATOR', 'Coordinateur'
        PRACTITIONER = 'PRACTITIONER', 'Praticien'

    class PractitionerType(models.TextChoices):
        ORTHOPHONISTE = 'orthophoniste', 'Orthophoniste'
        PSYCHOLOGUE = 'psychologue', 'Psychologue'
        KINESITHERAPEUTE = 'kinesitherapeute', 'Kinésithérapeute'
        ERGOTHERAPEUTE = 'ergotherapeute', 'Ergothérapeute'
        EDUCATEUR = 'educateur', 'Éducateur spécialisé'
        OTHER = 'other', 'Autre'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.PRACTITIONER,
    )
    practitioner_type = models.CharField(
        max_length=30,
        choices=PractitionerType.choices,
        blank=True,
    )

    class Meta:
        verbose_name = 'Utilisateur'
        verbose_name_plural = 'Utilisateurs'

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_coordinator(self):
        return self.role == self.Role.COORDINATOR

    @property
    def is_practitioner(self):
        return self.role == self.Role.PRACTITIONER


class AuditLog(models.Model):
    class Result(models.TextChoices):
        SUCCESS = 'SUCCESS', 'Succès'
        FAILURE = 'FAILURE', 'Échec'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='audit_logs'
    )
    action = models.CharField(max_length=50)  # LOGIN, VIEW_CHILD, CREATE_SESSION, etc.
    target_model = models.CharField(max_length=50, blank=True)
    target_id = models.CharField(max_length=100, blank=True)
    result = models.CharField(max_length=10, choices=Result.choices, default=Result.SUCCESS)
    reason = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'Journal d\'audit'
        verbose_name_plural = 'Journaux d\'audit'

    def __str__(self):
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.action} by {self.user} — {self.result}"
