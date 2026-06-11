"""
Priority scoring logic for Child profiles.
"""
from django.utils import timezone


def compute_priority_score(child):
    """
    Compute a priority score for a child.

    Breakdown:
    - Age component: max(0, 120 - age_in_months)  → younger = higher priority
    - Per NeedType:  severity_weight * 10
    - SUSPENDED status: -20 penalty

    Returns (score: int, breakdown: dict)
    """
    breakdown = {}

    # Age component
    today = timezone.now().date()
    delta = today - child.date_of_birth
    age_months = int(delta.days / 30.44)
    age_score = max(0, 120 - age_months)
    breakdown['age'] = {
        'age_months': age_months,
        'score': age_score,
        'label': f'{age_months} mois → +{age_score} pts',
    }

    # Needs component
    needs_score = 0
    needs_detail = []
    for need in child.needs.all():
        pts = need.severity_weight * 10
        needs_score += pts
        needs_detail.append(f'{need.name} (poids {need.severity_weight}) → +{pts} pts')
    breakdown['needs'] = {
        'score': needs_score,
        'detail': needs_detail,
    }

    # Status penalty
    status_score = 0
    if child.status == 'SUSPENDED':
        status_score = -20
    breakdown['status'] = {
        'score': status_score,
        'label': f'Statut {child.status} → {status_score} pts',
    }

    total = age_score + needs_score + status_score
    breakdown['total'] = total

    return total, breakdown
