"""
GraphQL schema for SpecialCare.
Endpoint: /graphql/

Exposes read-only queries for:
  - children list + detail (with priority score breakdown)
  - alerts list
  - dashboard KPIs

Authentication: Django session (same as REST API).
Practitioners see only their assigned children.
"""
import graphene
from graphene_django import DjangoObjectType

from apps.children.models import Child, NeedType
from apps.alerts.models import Alert
from apps.sessions.models import TherapySession
from apps.plans.models import InterventionPlan
from apps.children.services import compute_priority_score


# ── Types ──────────────────────────────────────────────────────────────────

class NeedTypeType(DjangoObjectType):
    class Meta:
        model = NeedType
        fields = ('id', 'name', 'severity_weight', 'description')


class ChildType(DjangoObjectType):
    priority_score_breakdown = graphene.JSONString()
    age_in_months = graphene.Int()

    class Meta:
        model = Child
        fields = (
            'id', 'first_name', 'last_name', 'date_of_birth',
            'gender', 'governorate', 'status', 'priority_score',
            'needs', 'notes', 'created_at', 'updated_at',
        )

    def resolve_priority_score_breakdown(self, info):
        _, breakdown = compute_priority_score(self)
        return breakdown

    def resolve_age_in_months(self, info):
        return self.age_in_months()


class AlertType(DjangoObjectType):
    class Meta:
        model = Alert
        fields = (
            'id', 'child', 'alert_type', 'severity',
            'message', 'triggered_by', 'is_read', 'created_at',
        )


class TherapySessionType(DjangoObjectType):
    class Meta:
        model = TherapySession
        fields = (
            'id', 'child', 'practitioner', 'session_date',
            'session_type', 'status', 'notes', 'recommendations',
        )


class KpiType(graphene.ObjectType):
    total_children    = graphene.Int()
    active_children   = graphene.Int()
    unread_alerts     = graphene.Int()
    high_alerts       = graphene.Int()
    expiring_plans    = graphene.Int()


# ── Queries ────────────────────────────────────────────────────────────────

class Query(graphene.ObjectType):

    # ── children ──────────────────────────────────────────────────────────
    children = graphene.List(
        ChildType,
        status=graphene.String(),
        governorate=graphene.String(),
        description="List children. Practitioners see only their assigned children.",
    )
    child = graphene.Field(
        ChildType,
        id=graphene.UUID(required=True),
        description="Get a single child by UUID.",
    )

    # ── alerts ─────────────────────────────────────────────────────────────
    alerts = graphene.List(
        AlertType,
        unread_only=graphene.Boolean(),
        severity=graphene.String(),
        description="List alerts visible to the current user.",
    )

    # ── sessions ───────────────────────────────────────────────────────────
    sessions = graphene.List(
        TherapySessionType,
        status=graphene.String(),
        description="List therapy sessions.",
    )

    # ── KPIs ───────────────────────────────────────────────────────────────
    kpis = graphene.Field(
        KpiType,
        description="Dashboard KPIs (coordinator/admin only).",
    )

    # ── resolvers ──────────────────────────────────────────────────────────

    def resolve_children(self, info, status=None, governorate=None):
        user = info.context.user
        if not user.is_authenticated:
            return Child.objects.none()
        if user.is_practitioner:
            qs = user.assigned_children.all()
        else:
            qs = Child.objects.all()
        if status:
            qs = qs.filter(status=status)
        if governorate:
            qs = qs.filter(governorate=governorate)
        return qs.prefetch_related('needs').order_by('-priority_score')

    def resolve_child(self, info, id):
        user = info.context.user
        if not user.is_authenticated:
            return None
        try:
            child = Child.objects.get(pk=id)
        except Child.DoesNotExist:
            return None
        if user.is_practitioner and child not in user.assigned_children.all():
            return None   # retourne null silencieusement (pas d'info sur l'existence)
        return child

    def resolve_alerts(self, info, unread_only=False, severity=None):
        user = info.context.user
        if not user.is_authenticated:
            return Alert.objects.none()
        if user.is_practitioner:
            qs = Alert.objects.filter(child__in=user.assigned_children.all())
        else:
            qs = Alert.objects.all()
        if unread_only:
            qs = qs.filter(is_read=False)
        if severity:
            qs = qs.filter(severity=severity)
        return qs.order_by('-created_at')

    def resolve_sessions(self, info, status=None):
        user = info.context.user
        if not user.is_authenticated:
            return TherapySession.objects.none()
        if user.is_practitioner:
            qs = TherapySession.objects.filter(practitioner=user)
        else:
            qs = TherapySession.objects.all()
        if status:
            qs = qs.filter(status=status)
        return qs.select_related('child', 'session_type').order_by('-session_date')

    def resolve_kpis(self, info):
        import datetime
        user = info.context.user
        if not user.is_authenticated or user.is_practitioner:
            return None
        today = datetime.date.today()
        return KpiType(
            total_children=Child.objects.count(),
            active_children=Child.objects.exclude(status__in=['CLOSED', 'SUSPENDED']).count(),
            unread_alerts=Alert.objects.filter(is_read=False).count(),
            high_alerts=Alert.objects.filter(is_read=False, severity='HIGH').count(),
            expiring_plans=InterventionPlan.objects.filter(
                status='ACTIVE',
                end_date__lte=today + datetime.timedelta(days=7),
            ).count(),
        )


schema = graphene.Schema(query=Query)
