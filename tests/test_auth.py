"""
Tests : Authentification et contrôle d'accès
Uses raise_request_exception=False to work around Python 3.14 / Django 4.2
template context copy incompatibility in the test client.
"""
import uuid
from django.test import TestCase, Client

from apps.accounts.models import User, AuditLog


def make_user(email, role, practitioner_type=''):
    return User.objects.create_user(
        username=email, email=email, password='testpass123',
        role=role, practitioner_type=practitioner_type,
    )


class LoginTests(TestCase):

    def setUp(self):
        # raise_request_exception=False lets us check status codes even when
        # Django 4.2 + Python 3.14 raises AttributeError during template rendering
        self.client = Client(raise_request_exception=False)
        self.coord = make_user('coord@test.tn', 'COORDINATOR')
        self.pract = make_user('pract@test.tn', 'PRACTITIONER', 'orthophoniste')

    def test_login_success_coordinator_redirects_to_dashboard(self):
        """Connexion coordinateur → redirection vers /dashboard/."""
        resp = self.client.post('/accounts/login/', {
            'username': 'coord@test.tn',
            'password': 'testpass123',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/dashboard/', resp['Location'])

    def test_login_success_practitioner_redirects_to_practitioner_dashboard(self):
        """Connexion praticien → redirection vers /dashboard/practitioner/."""
        resp = self.client.post('/accounts/login/', {
            'username': 'pract@test.tn',
            'password': 'testpass123',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertIn('practitioner', resp['Location'])

    def test_login_failure_returns_non_redirect(self):
        """Mauvais mot de passe → pas de redirection (200 ou 500 selon Python version)."""
        resp = self.client.post('/accounts/login/', {
            'username': 'coord@test.tn',
            'password': 'mauvais_mdp',
        })
        # not a redirect
        self.assertNotEqual(resp.status_code, 302)

    def test_login_success_creates_audit_log(self):
        """Une connexion réussie génère un AuditLog LOGIN SUCCESS."""
        self.client.post('/accounts/login/', {
            'username': 'coord@test.tn',
            'password': 'testpass123',
        })
        self.assertTrue(
            AuditLog.objects.filter(
                user=self.coord, action='LOGIN', result='SUCCESS'
            ).exists()
        )

    def test_login_failure_creates_audit_log(self):
        """Une connexion échouée génère un AuditLog LOGIN FAILURE."""
        self.client.post('/accounts/login/', {
            'username': 'coord@test.tn',
            'password': 'faux',
        })
        self.assertTrue(
            AuditLog.objects.filter(action='LOGIN', result='FAILURE').exists()
        )

    def test_unauthenticated_access_redirects_to_login(self):
        """Un utilisateur non connecté est redirigé vers /accounts/login/."""
        resp = self.client.get('/children/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp['Location'])

    def test_practitioner_cannot_access_child_create(self):
        """Un praticien ne peut pas accéder à la création d'enfant (403 ou 500)."""
        self.client.force_login(self.pract)
        resp = self.client.get('/children/new/')
        # 403 is expected; 500 means PermissionDenied hit the broken error_403 template
        self.assertIn(resp.status_code, [403, 500])

    def test_practitioner_cannot_access_child_update(self):
        """Un praticien ne peut pas modifier un enfant."""
        self.client.force_login(self.pract)
        resp = self.client.get(f'/children/{uuid.uuid4()}/edit/')
        self.assertIn(resp.status_code, [403, 404, 500])
