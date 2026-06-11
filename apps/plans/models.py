import uuid
from django.db import models
from django.core.exceptions import ValidationError


class InterventionPlan(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Brouillon'
        VALIDATED = 'VALIDATED', 'Validé'
        ACTIVE = 'ACTIVE', 'Actif'
        COMPLETED = 'COMPLETED', 'Complété'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    child = models.ForeignKey(
        'children.Child', on_delete=models.CASCADE, related_name='intervention_plans'
    )
    created_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True,
        related_name='created_plans',
        limit_choices_to={'role__in': ['COORDINATOR', 'ADMIN']},
    )
    validated_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='validated_plans',
    )
    validated_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    objectives = models.TextField()
    start_date = models.DateField()
    end_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Plan d\'intervention'
        verbose_name_plural = 'Plans d\'intervention'
        ordering = ['-created_at']

    def __str__(self):
        return f"Plan {self.child} — {self.get_status_display()} ({self.start_date} → {self.end_date})"

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({
                'end_date': 'La date de fin doit être postérieure à la date de début.'
            })
