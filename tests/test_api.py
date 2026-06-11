"""
Tests : API REST et GraphQL
"""
import datetime
import json
from django.test import TestCase, Client
from django.utils import timezone

from apps.accounts.models import User
from apps.children.models import Child, NeedType
from apps.alerts.models import Alert
from apps.sessions.models import TherapySession


def make_user(email, role):
    return User.objects.create_user(
        username=email, email=email, password='pass123', role=role,
    )


def make_child(coord):
    need, _ = NeedType.objects.get_or_create(name='Autisme', defaults={'severity_weight': 3})
    today = timezone.now().date()
    child = Child.objects.create(
        first_name='API', last_name='Test',
        date_of_birth=today - datetime.timedelta(days=365 * 3),
        gender='F', governorate='sfax',
        status='NEW', created_by=coord,
    )
    child.needs.add(need)
    return child


# ── Tests REST ─────────────────────────────────────────────────────────────

class RestApiTests(TestCase):

    def setUp(self):
        self.client  = Client()
        self.coord   = make_user('coord@test.tn', 'COORDINATOR')
        self.pract   = make_user('pract@test.tn', 'PRACTITIONER')
        self.child   = make_child(self.coord)
        self.child.assigned_practitioners.add(self.pract)

    def test_api_child_list_unauthenticated_returns_403(self):
        """API enfants sans auth → 403."""
        resp = self.client.get('/api/children/')
        self.assertEqual(resp.status_code, 403)

    def test_api_child_list_coordinator_sees_all(self):
        """Coordinateur voit tous les enfants."""
        self.client.force_login(self.coord)
        resp = self.client.get('/api/children/')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(len(data), 1)

    def test_api_child_list_practitioner_sees_only_assigned(self):
        """Praticien voit seulement ses enfants assignés."""
        other_child = make_child(self.coord)  # non assigné au praticien
        self.client.force_login(self.pract)
        resp = self.client.get('/api/children/')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        ids = [d['id'] for d in data]
        self.assertIn(str(self.child.pk), ids)
        self.assertNotIn(str(other_child.pk), ids)

    def test_api_child_detail_contains_priority_breakdown(self):
        """Le détail d'un enfant contient la décomposition du score."""
        self.client.force_login(self.coord)
        resp = self.client.get(f'/api/children/{self.child.pk}/')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertIn('priority_score_breakdown', data)
        breakdown = data['priority_score_breakdown']
        self.assertIn('age', breakdown)
        self.assertIn('needs', breakdown)
        self.assertIn('total', breakdown)

    def test_api_practitioner_access_denied_unassigned_child(self):
        """Failure 2A via API : praticien non assigné → 403."""
        other_child = make_child(self.coord)  # pas assigné au praticien
        self.client.force_login(self.pract)
        resp = self.client.get(f'/api/children/{other_child.pk}/')
        self.assertEqual(resp.status_code, 403)
        data = json.loads(resp.content)
        self.assertEqual(data['error'], 'ACCESS_DENIED')

    def test_api_kpis_requires_coordinator(self):
        """KPIs refusés aux praticiens."""
        self.client.force_login(self.pract)
        resp = self.client.get('/api/dashboard/kpis/')
        self.assertEqual(resp.status_code, 403)

    def test_api_kpis_coordinator_returns_data(self):
        """Coordinateur obtient les KPIs."""
        self.client.force_login(self.coord)
        resp = self.client.get('/api/dashboard/kpis/')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertIn('total_children', data)
        self.assertIn('children_by_status', data)
        self.assertEqual(data['total_children'], 1)

    def test_api_alert_list_empty_by_default(self):
        """Liste d'alertes vide au départ."""
        self.client.force_login(self.coord)
        resp = self.client.get('/api/alerts/')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data, [])

    def test_api_alert_mark_read(self):
        """Marquer une alerte comme lue via API."""
        alert = Alert.objects.create(
            child=self.child,
            alert_type='MISSED_SESSIONS',
            severity='HIGH',
            message='Test',
        )
        self.assertFalse(alert.is_read)
        self.client.force_login(self.coord)
        resp = self.client.post(f'/api/alerts/{alert.pk}/read/')
        self.assertEqual(resp.status_code, 200)
        alert.refresh_from_db()
        self.assertTrue(alert.is_read)


# ── Tests GraphQL ──────────────────────────────────────────────────────────

class GraphQLTests(TestCase):

    def setUp(self):
        self.client = Client()
        self.coord  = make_user('coord@test.tn', 'COORDINATOR')
        self.pract  = make_user('pract@test.tn', 'PRACTITIONER')
        self.child  = make_child(self.coord)
        self.child.assigned_practitioners.add(self.pract)

    def _gql(self, query, user=None):
        if user:
            self.client.force_login(user)
        return self.client.post(
            '/graphql/',
            data=json.dumps({'query': query}),
            content_type='application/json',
        )

    def test_graphql_children_unauthenticated_returns_empty(self):
        """Sans auth → liste vide (pas d'erreur, juste données vides)."""
        resp = self._gql('{ children { id firstName } }')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data['data']['children'], [])

    def test_graphql_children_coordinator_sees_all(self):
        """Coordinateur voit tous les enfants via GraphQL."""
        resp = self._gql('{ children { id firstName lastName status } }', user=self.coord)
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(len(data['data']['children']), 1)
        self.assertEqual(data['data']['children'][0]['firstName'], 'API')

    def test_graphql_children_practitioner_sees_only_assigned(self):
        """Praticien voit seulement ses enfants via GraphQL."""
        make_child(self.coord)  # enfant non assigné au praticien
        resp = self._gql('{ children { id } }', user=self.pract)
        data = json.loads(resp.content)
        # seul 1 enfant visible (celui assigné)
        self.assertEqual(len(data['data']['children']), 1)

    def test_graphql_child_with_priority_breakdown(self):
        """Détail enfant via GraphQL inclut le score breakdown."""
        resp = self._gql(
            f'{{ child(id: "{self.child.pk}") '
            f'{{ firstName priorityScore priorityScoreBreakdown }} }}',
            user=self.coord,
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        child_data = data['data']['child']
        self.assertIsNotNone(child_data)
        self.assertIsNotNone(child_data['priorityScoreBreakdown'])

    def test_graphql_kpis_coordinator(self):
        """KPIs disponibles via GraphQL pour le coordinateur."""
        resp = self._gql(
            '{ kpis { totalChildren activeChildren unreadAlerts } }',
            user=self.coord,
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        kpis = data['data']['kpis']
        self.assertIsNotNone(kpis)
        self.assertEqual(kpis['totalChildren'], 1)

    def test_graphql_kpis_practitioner_returns_null(self):
        """KPIs null pour un praticien (non autorisé)."""
        resp = self._gql('{ kpis { totalChildren } }', user=self.pract)
        data = json.loads(resp.content)
        self.assertIsNone(data['data']['kpis'])

    def test_graphql_alerts_filter_unread(self):
        """Filtre alertes non lues via GraphQL."""
        Alert.objects.create(
            child=self.child, alert_type='MISSED_SESSIONS',
            severity='HIGH', message='Test alerte', is_read=False,
        )
        Alert.objects.create(
            child=self.child, alert_type='INACTIVITY',
            severity='LOW', message='Déjà lue', is_read=True,
        )
        resp = self._gql(
            '{ alerts(unreadOnly: true) { id alertType isRead } }',
            user=self.coord,
        )
        data = json.loads(resp.content)
        alerts = data['data']['alerts']
        self.assertEqual(len(alerts), 1)
        self.assertFalse(alerts[0]['isRead'])
