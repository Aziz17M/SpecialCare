import uuid
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone


class TherapySession(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Planifiée'
        COMPLETED = 'COMPLETED', 'Complétée'
        MISSED = 'MISSED', 'Manquée'
        CANCELLED = 'CANCELLED', 'Annulée'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    child = models.ForeignKey(
        'children.Child', on_delete=models.CASCADE, related_name='therapy_sessions'
    )
    practitioner = models.ForeignKey(
        'accounts.User', on_delete=models.CASCADE, related_name='therapy_sessions',
        limit_choices_to={'role': 'PRACTITIONER'},
    )
    session_date = models.DateField()
    session_type = models.ForeignKey(
        'children.NeedType', on_delete=models.SET_NULL, null=True, related_name='sessions'
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.SCHEDULED)
    notes = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Séance de thérapie'
        verbose_name_plural = 'Séances de thérapie'
        ordering = ['-session_date']

    def __str__(self):
        return f"Séance {self.child} — {self.session_date} ({self.get_status_display()})"

    def clean(self):
        # Cannot create session for a CLOSED child
        if self.child_id and self.child.status == 'CLOSED':
            raise ValidationError('Impossible de créer une séance pour un enfant clôturé.')

        # Session date cannot be more than 30 days in the future
        if self.session_date:
            today = timezone.now().date()
            delta = (self.session_date - today).days
            if delta > 30:
                raise ValidationError({
                    'session_date': 'La date de séance ne peut pas dépasser 30 jours dans le futur.'
                })
