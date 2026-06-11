"""
Management command: check_alerts
Run periodically (e.g. daily cron) to generate system alerts.

Usage:
    python manage.py check_alerts
"""
from django.core.management.base import BaseCommand
from apps.alerts.services import check_plan_expiring_alert
from apps.alerts.engine import check_missed_sessions, check_inactivity


class Command(BaseCommand):
    help = 'Run all alert checks and create Alert records as needed (idempotent).'

    def handle(self, *args, **options):
        self.stdout.write('Running alert checks...')

        n = check_plan_expiring_alert()
        self.stdout.write(self.style.SUCCESS(f'  Plan expiring alerts created: {n}'))

        check_missed_sessions()
        self.stdout.write(self.style.SUCCESS('  Missed sessions check done.'))

        check_inactivity()
        self.stdout.write(self.style.SUCCESS('  Inactivity check done.'))

        self.stdout.write(self.style.SUCCESS('All checks complete.'))
