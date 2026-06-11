"""
Tests : Calcul du score de priorité
apps/children/services.py → compute_priority_score()
"""
import datetime
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.children.models import Child, NeedType
from apps.children.services import compute_priority_score


def make_need(name='Autisme', weight=3):
    need, _ = NeedType.objects.get_or_create(name=name, defaults={'severity_weight': weight})
    return need


def make_child(age_months=24, status='NEW', needs=None):
    today = timezone.now().date()
    dob = today - datetime.timedelta(days=int(age_months * 30.44))
    user = User.objects.create_user(
        username=f'coord_{age_months}_{status}_{id(needs)}',
        password='pass',
        role='COORDINATOR',
    )
    child = Child.objects.create(
        first_name='Test', last_name='Enfant',
        date_of_birth=dob, gender='M',
        governorate='tunis', status=status,
        created_by=user,
    )
    if needs:
        child.needs.set(needs)
    return child


class PriorityScoreTests(TestCase):

    def test_young_child_age_score_close_to_114(self):
        """Un enfant de ~6 mois doit avoir un score d'âge proche de 114 (±2)."""
        child = make_child(age_months=6, needs=[make_need('Autisme', 3)])
        score, breakdown = compute_priority_score(child)
        age_score = breakdown['age']['score']
        # 30.44 days/month approximation means age in months can be 5 or 6
        self.assertGreaterEqual(age_score, 112)
        self.assertLessEqual(age_score, 116)

    def test_older_child_age_score_zero(self):
        """Un enfant de 15 ans (180 mois) a un score d'âge de 0."""
        child = make_child(age_months=180, needs=[make_need('TDAH', 2)])
        score, breakdown = compute_priority_score(child)
        self.assertEqual(breakdown['age']['score'], 0)

    def test_needs_contribution(self):
        """Autisme (poids 3) contribue +30 pts, TDAH (poids 2) +20 pts."""
        autisme = make_need('Autisme', 3)
        tdah = make_need('TDAH', 2)
        child = make_child(age_months=60, needs=[autisme, tdah])
        score, breakdown = compute_priority_score(child)
        self.assertEqual(breakdown['needs']['score'], 50)  # 30 + 20

    def test_suspended_status_penalty(self):
        """Statut SUSPENDED applique une pénalité de -20 pts."""
        child = make_child(age_months=24, status='SUSPENDED', needs=[make_need('Autisme', 3)])
        score, breakdown = compute_priority_score(child)
        self.assertEqual(breakdown['status']['score'], -20)

    def test_non_suspended_no_penalty(self):
        """Aucune pénalité pour les autres statuts."""
        for i, status in enumerate(['NEW', 'PLAN_ACTIVE', 'IN_FOLLOW_UP', 'CLOSED']):
            need = make_need(f'Need_{i}', 1)
            child = make_child(age_months=24, status=status, needs=[need])
            _, breakdown = compute_priority_score(child)
            self.assertEqual(breakdown['status']['score'], 0,
                             f"Pénalité inattendue pour {status}")

    def test_total_is_sum_of_components(self):
        """Le total doit être la somme des 3 composantes."""
        child = make_child(age_months=12, needs=[make_need('Autisme', 3)])
        score, breakdown = compute_priority_score(child)
        expected = (breakdown['age']['score']
                    + breakdown['needs']['score']
                    + breakdown['status']['score'])
        self.assertEqual(score, expected)
        self.assertEqual(breakdown['total'], expected)

    def test_score_updates_after_need_added(self):
        """Le score doit augmenter quand on ajoute un besoin."""
        # compute score manually before adding a need
        child = make_child(age_months=24, needs=[make_need('Dyslexie', 1)])
        score_before, _ = compute_priority_score(child)
        autisme = make_need('Autisme', 3)
        child.needs.add(autisme)
        score_after, _ = compute_priority_score(child)
        self.assertGreater(score_after, score_before)

    def test_higher_severity_means_higher_score(self):
        """Un besoin de poids 3 donne un score plus élevé qu'un poids 1."""
        child_low  = make_child(age_months=24, needs=[make_need('Dyslexie', 1)])
        child_high = make_child(age_months=24, needs=[make_need('Autisme', 3)])
        score_low,  _ = compute_priority_score(child_low)
        score_high, _ = compute_priority_score(child_high)
        self.assertGreater(score_high, score_low)
