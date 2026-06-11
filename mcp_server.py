"""
SpecialCare MCP Server
======================
Expose les données SpecialCare via le protocole MCP (Model Context Protocol).
Un agent IA (ex: Claude) peut appeler ces outils directement.

Lancement :
    python specialcare/mcp_server.py

Outils disponibles :
    - list_children       : liste les enfants avec filtres
    - get_child           : détail d'un enfant + score de priorité
    - list_alerts         : alertes non lues ou filtrées
    - list_sessions       : séances de thérapie
    - get_dashboard_kpis  : indicateurs clés du tableau de bord
    - search_children     : recherche par nom
"""

import os
import sys
import django

# ── Initialisation Django ──────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

# ── Imports après setup ────────────────────────────────────────────────────
import datetime
from mcp.server.fastmcp import FastMCP

from apps.children.models import Child, NeedType
from apps.alerts.models import Alert
from apps.sessions.models import TherapySession
from apps.plans.models import InterventionPlan
from apps.children.services import compute_priority_score

# ── Serveur MCP ────────────────────────────────────────────────────────────
mcp = FastMCP(
    name="SpecialCare",
    instructions=(
        "Tu es connecté à la base de données SpecialCare — une plateforme de coordination "
        "pour enfants à besoins spéciaux en Tunisie. "
        "Utilise les outils disponibles pour répondre aux questions sur les enfants, "
        "les séances, les alertes et les plans d'intervention."
    ),
)


# ── Outil 1 : Lister les enfants ───────────────────────────────────────────

@mcp.tool()
def list_children(
    status: str = "",
    governorate: str = "",
    min_priority: int = 0,
) -> list[dict]:
    """
    Retourne la liste des enfants enregistrés dans SpecialCare.

    Paramètres optionnels :
    - status       : filtrer par statut (NEW, UNDER_EVALUATION, PLAN_ACTIVE,
                     IN_FOLLOW_UP, SUSPENDED, CLOSED)
    - governorate  : filtrer par gouvernorat (ex: tunis, sfax, sousse...)
    - min_priority : score de priorité minimum
    """
    qs = Child.objects.prefetch_related('needs', 'assigned_practitioners').all()
    if status:
        qs = qs.filter(status=status)
    if governorate:
        qs = qs.filter(governorate=governorate)
    if min_priority:
        qs = qs.filter(priority_score__gte=min_priority)

    results = []
    for child in qs.order_by('-priority_score'):
        results.append({
            'id':             str(child.id),
            'name':           f"{child.first_name} {child.last_name}",
            'age_months':     child.age_in_months(),
            'gender':         child.get_gender_display(),
            'governorate':    child.get_governorate_display(),
            'status':         child.get_status_display(),
            'priority_score': child.priority_score,
            'needs':          [n.name for n in child.needs.all()],
            'practitioners':  [p.email for p in child.assigned_practitioners.all()],
        })
    return results


# ── Outil 2 : Détail d'un enfant ───────────────────────────────────────────

@mcp.tool()
def get_child(child_id: str) -> dict:
    """
    Retourne le profil complet d'un enfant ainsi que le détail
    du calcul de son score de priorité.

    Paramètre :
    - child_id : UUID de l'enfant (obtenu via list_children)
    """
    try:
        child = Child.objects.prefetch_related('needs', 'assigned_practitioners').get(pk=child_id)
    except (Child.DoesNotExist, ValueError):
        return {'error': f'Enfant {child_id} introuvable.'}

    score, breakdown = compute_priority_score(child)

    # sessions récentes
    recent_sessions = list(
        TherapySession.objects
        .filter(child=child)
        .order_by('-session_date')[:5]
        .values('session_date', 'status', 'notes')
    )

    return {
        'id':              str(child.id),
        'first_name':      child.first_name,
        'last_name':       child.last_name,
        'date_of_birth':   str(child.date_of_birth),
        'age_months':      child.age_in_months(),
        'gender':          child.get_gender_display(),
        'governorate':     child.get_governorate_display(),
        'status':          child.get_status_display(),
        'notes':           child.notes,
        'needs':           [{'name': n.name, 'severity_weight': n.severity_weight}
                            for n in child.needs.all()],
        'assigned_practitioners': [p.email for p in child.assigned_practitioners.all()],
        'priority_score':  score,
        'priority_breakdown': {
            'age_contribution':    breakdown['age']['score'],
            'age_detail':          breakdown['age']['label'],
            'needs_contribution':  breakdown['needs']['score'],
            'needs_detail':        breakdown['needs']['detail'],
            'status_penalty':      breakdown['status']['score'],
            'total':               breakdown['total'],
        },
        'recent_sessions': [
            {**s, 'session_date': str(s['session_date'])}
            for s in recent_sessions
        ],
    }


# ── Outil 3 : Lister les alertes ───────────────────────────────────────────

@mcp.tool()
def list_alerts(
    unread_only: bool = True,
    severity: str = "",
    alert_type: str = "",
) -> list[dict]:
    """
    Retourne les alertes du système SpecialCare.

    Paramètres :
    - unread_only : si True (défaut), retourne seulement les alertes non lues
    - severity    : filtrer par sévérité (LOW, MEDIUM, HIGH)
    - alert_type  : filtrer par type (MISSED_SESSIONS, PLAN_EXPIRING,
                    UNAUTHORIZED_ACCESS, VALIDATION_REQUIRED, INACTIVITY)
    """
    qs = Alert.objects.select_related('child').order_by('-created_at')
    if unread_only:
        qs = qs.filter(is_read=False)
    if severity:
        qs = qs.filter(severity=severity)
    if alert_type:
        qs = qs.filter(alert_type=alert_type)

    return [
        {
            'id':           str(a.id),
            'child':        str(a.child),
            'type':         a.get_alert_type_display(),
            'severity':     a.get_severity_display(),
            'message':      a.message,
            'triggered_by': a.triggered_by,
            'is_read':      a.is_read,
            'created_at':   str(a.created_at),
        }
        for a in qs[:50]
    ]


# ── Outil 4 : Lister les séances ───────────────────────────────────────────

@mcp.tool()
def list_sessions(
    status: str = "",
    child_name: str = "",
) -> list[dict]:
    """
    Retourne les séances de thérapie enregistrées.

    Paramètres :
    - status     : filtrer par statut (SCHEDULED, COMPLETED, MISSED, CANCELLED)
    - child_name : filtrer par nom partiel de l'enfant
    """
    qs = TherapySession.objects.select_related('child', 'practitioner', 'session_type').all()
    if status:
        qs = qs.filter(status=status)
    if child_name:
        qs = qs.filter(child__first_name__icontains=child_name) | \
             qs.filter(child__last_name__icontains=child_name)

    return [
        {
            'id':           str(s.id),
            'child':        str(s.child),
            'practitioner': s.practitioner.email,
            'session_date': str(s.session_date),
            'type':         str(s.session_type) if s.session_type else '—',
            'status':       s.get_status_display(),
            'notes':        s.notes[:100] if s.notes else '',
        }
        for s in qs.order_by('-session_date')[:50]
    ]


# ── Outil 5 : KPIs du tableau de bord ─────────────────────────────────────

@mcp.tool()
def get_dashboard_kpis() -> dict:
    """
    Retourne les indicateurs clés du tableau de bord SpecialCare :
    - nombre d'enfants actifs
    - alertes critiques non lues
    - séances manquées ce mois
    - plans expirant dans 7 jours
    - répartition des enfants par statut
    """
    today = datetime.date.today()

    by_status = {
        s.label: Child.objects.filter(status=s.value).count()
        for s in Child.Status
    }

    return {
        'total_children':    Child.objects.count(),
        'active_children':   Child.objects.exclude(status__in=['CLOSED', 'SUSPENDED']).count(),
        'unread_alerts':     Alert.objects.filter(is_read=False).count(),
        'high_alerts':       Alert.objects.filter(is_read=False, severity='HIGH').count(),
        'missed_this_month': TherapySession.objects.filter(
            status='MISSED',
            session_date__year=today.year,
            session_date__month=today.month,
        ).count(),
        'expiring_plans':    InterventionPlan.objects.filter(
            status='ACTIVE',
            end_date__lte=today + datetime.timedelta(days=7),
        ).count(),
        'children_by_status': by_status,
    }


# ── Outil 6 : Recherche d'enfants ─────────────────────────────────────────

@mcp.tool()
def search_children(query: str) -> list[dict]:
    """
    Recherche des enfants par nom (prénom ou nom de famille).

    Paramètre :
    - query : texte à rechercher (ex: "Ahmed", "Ben Ali")
    """
    qs = Child.objects.filter(
        first_name__icontains=query
    ) | Child.objects.filter(
        last_name__icontains=query
    )
    return [
        {
            'id':             str(c.id),
            'name':           f"{c.first_name} {c.last_name}",
            'status':         c.get_status_display(),
            'governorate':    c.get_governorate_display(),
            'priority_score': c.priority_score,
        }
        for c in qs.distinct().order_by('-priority_score')[:20]
    ]


# ── Point d'entrée ─────────────────────────────────────────────────────────

if __name__ == '__main__':
    print("🏥 SpecialCare MCP Server démarré")
    print("   Outils disponibles :")
    print("   - list_children      : lister les enfants")
    print("   - get_child          : détail + score de priorité")
    print("   - list_alerts        : alertes du système")
    print("   - list_sessions      : séances de thérapie")
    print("   - get_dashboard_kpis : KPIs du tableau de bord")
    print("   - search_children    : recherche par nom")
    print()
    mcp.run(transport='stdio')
