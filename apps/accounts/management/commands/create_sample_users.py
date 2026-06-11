"""
Management command: create_sample_users
Creates the four sample accounts defined in the spec.
Safe to run multiple times (uses get_or_create).
"""
from django.core.management.base import BaseCommand
from apps.accounts.models import User


SAMPLE_USERS = [
    {
        'username': 'admin@specialcare.tn',
        'email': 'admin@specialcare.tn',
        'password': 'admin123',
        'first_name': 'Admin',
        'last_name': 'SpecialCare',
        'role': User.Role.ADMIN,
        'is_staff': True,
        'is_superuser': True,
    },
    {
        'username': 'coord@specialcare.tn',
        'email': 'coord@specialcare.tn',
        'password': 'coord123',
        'first_name': 'Coordinateur',
        'last_name': 'Principal',
        'role': User.Role.COORDINATOR,
    },
    {
        'username': 'pract1@specialcare.tn',
        'email': 'pract1@specialcare.tn',
        'password': 'pract123',
        'first_name': 'Praticien',
        'last_name': 'Orthophoniste',
        'role': User.Role.PRACTITIONER,
        'practitioner_type': User.PractitionerType.ORTHOPHONISTE,
    },
    {
        'username': 'pract2@specialcare.tn',
        'email': 'pract2@specialcare.tn',
        'password': 'pract234',
        'first_name': 'Praticien',
        'last_name': 'Psychologue',
        'role': User.Role.PRACTITIONER,
        'practitioner_type': User.PractitionerType.PSYCHOLOGUE,
    },
]


class Command(BaseCommand):
    help = 'Create sample user accounts for development/testing.'

    def handle(self, *args, **options):
        for data in SAMPLE_USERS:
            password = data.pop('password')
            user, created = User.objects.get_or_create(
                username=data['username'],
                defaults=data,
            )
            if created:
                user.set_password(password)
                user.save()
                self.stdout.write(self.style.SUCCESS(f'  Created: {user.username} ({user.role})'))
            else:
                self.stdout.write(f'  Already exists: {user.username}')
            data['password'] = password  # restore for idempotency
