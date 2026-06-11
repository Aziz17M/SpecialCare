import uuid
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone


GOVERNORATES = [
    ('tunis', 'Tunis'), ('ariana', 'Ariana'), ('ben_arous', 'Ben Arous'),
    ('manouba', 'Manouba'), ('nabeul', 'Nabeul'), ('zaghouan', 'Zaghouan'),
    ('bizerte', 'Bizerte'), ('beja', 'Béja'), ('jendouba', 'Jendouba'),
    ('kef', 'Le Kef'), ('siliana', 'Siliana'), ('sousse', 'Sousse'),
    ('monastir', 'Monastir'), ('mahdia', 'Mahdia'), ('sfax', 'Sfax'),
    ('kairouan', 'Kairouan'), ('kasserine', 'Kasserine'), ('sidi_bouzid', 'Sidi Bouzid'),
    ('gabes', 'Gabès'), ('mednine', 'Médenine'), ('tataouine', 'Tataouine'),
    ('gafsa', 'Gafsa'), ('tozeur', 'Tozeur'), ('kebili', 'Kébili'),
]


class NeedType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    severity_weight = models.IntegerField(
        default=1,
        help_text='1=Léger, 2=Modéré, 3=Sévère'
    )

    class Meta:
        verbose_name = 'Type de besoin'
        verbose_name_plural = 'Types de besoins'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} (poids: {self.severity_weight})"

    def clean(self):
        if not (1 <= self.severity_weight <= 3):
            raise ValidationError({'severity_weight': 'Le poids doit être entre 1 et 3.'})


class Child(models.Model):
    class Gender(models.TextChoices):
        MALE = 'M', 'Masculin'
        FEMALE = 'F', 'Féminin'

    class Status(models.TextChoices):
        NEW = 'NEW', 'Nouveau'
        UNDER_EVALUATION = 'UNDER_EVALUATION', 'En évaluation'
        PLAN_ACTIVE = 'PLAN_ACTIVE', 'Plan actif'
        IN_FOLLOW_UP = 'IN_FOLLOW_UP', 'En suivi'
        SUSPENDED = 'SUSPENDED', 'Suspendu'
        CLOSED = 'CLOSED', 'Clôturé'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=1, choices=Gender.choices)
    governorate = models.CharField(max_length=30, choices=GOVERNORATES)
    needs = models.ManyToManyField(NeedType, related_name='children')
    assigned_practitioners = models.ManyToManyField(
        'accounts.User',
        related_name='assigned_children',
        blank=True,
        limit_choices_to={'role': 'PRACTITIONER'},
    )
    created_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True,
        related_name='created_children'
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    priority_score = models.IntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Enfant'
        verbose_name_plural = 'Enfants'
        ordering = ['-priority_score', 'last_name']

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def clean(self):
        if self.date_of_birth:
            today = timezone.now().date()
            age_years = (today - self.date_of_birth).days / 365.25
            if age_years < 0 or age_years > 18:
                raise ValidationError({
                    'date_of_birth': 'L\'enfant doit avoir entre 0 et 18 ans.'
                })

    def age_in_months(self):
        today = timezone.now().date()
        delta = today - self.date_of_birth
        return int(delta.days / 30.44)
