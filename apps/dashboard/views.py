import csv
import datetime
import io
import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render

from apps.accounts.models import AuditLog
from apps.accounts.permissions import coordinator_required
from apps.alerts.models import Alert
from apps.children.models import Child, NeedType
from apps.plans.models import InterventionPlan
from apps.sessions.models import TherapySession


# ── helpers ────────────────────────────────────────────────────────────────

def _get_kpis(date_from=None, date_to=None, governorate=None, need_id=None):
    today = datetime.date.today()
    child_qs = Child.objects.all()
    if governorate:
        child_qs = child_qs.filter(governorate=governorate)
    if need_id:
        child_qs = child_qs.filter(needs__id=need_id)
    session_qs = TherapySession.objects.all()
    if date_from:
        session_qs = session_qs.filter(session_date__gte=date_from)
    if date_to:
        session_qs = session_qs.filter(session_date__lte=date_to)
    return {
        'active_children': child_qs.exclude(status__in=['CLOSED', 'SUSPENDED']).count(),
        'high_alerts': Alert.objects.filter(is_read=False, severity='HIGH').count(),
        'missed_sessions_this_month': session_qs.filter(
            status='MISSED',
            session_date__year=today.year,
            session_date__month=today.month,
        ).count(),
        'expiring_plans': InterventionPlan.objects.filter(
            status='ACTIVE',
            end_date__lte=today + datetime.timedelta(days=7),
        ).count(),
    }


def _children_by_status(governorate=None, need_id=None):
    qs = Child.objects.all()
    if governorate:
        qs = qs.filter(governorate=governorate)
    if need_id:
        qs = qs.filter(needs__id=need_id)
    return {s.value: qs.filter(status=s.value).count() for s in Child.Status}


def _top_needs(limit=5):
    from django.db.models import Count
    return list(
        NeedType.objects.annotate(child_count=Count('children'))
        .order_by('-child_count')[:limit]
        .values('name', 'child_count')
    )


def _sessions_by_week(weeks=8):
    today = datetime.date.today()
    result = []
    for i in range(weeks - 1, -1, -1):
        week_start = today - datetime.timedelta(days=today.weekday() + 7 * i)
        week_end = week_start + datetime.timedelta(days=6)
        label = week_start.strftime('S%W')
        completed = TherapySession.objects.filter(
            session_date__range=(week_start, week_end), status='COMPLETED'
        ).count()
        missed = TherapySession.objects.filter(
            session_date__range=(week_start, week_end), status='MISSED'
        ).count()
        result.append({'week': label, 'completed': completed, 'missed': missed})
    return result


def _children_by_governorate(limit=10):
    from django.db.models import Count
    return list(
        Child.objects.values('governorate')
        .annotate(count=Count('id'))
        .order_by('-count')[:limit]
    )


# ── coordinator dashboard ──────────────────────────────────────────────────

@login_required
def dashboard_index(request):
    user = request.user
    if user.is_practitioner:
        return practitioner_dashboard(request)

    date_from_str = request.GET.get('date_from', '')
    date_to_str = request.GET.get('date_to', '')
    governorate = request.GET.get('governorate', '')
    need_id = request.GET.get('need', '')

    date_from = date_to = None
    try:
        if date_from_str:
            date_from = datetime.date.fromisoformat(date_from_str)
        if date_to_str:
            date_to = datetime.date.fromisoformat(date_to_str)
    except ValueError:
        pass

    kpis = _get_kpis(date_from, date_to, governorate or None, need_id or None)
    status_data = _children_by_status(governorate or None, need_id or None)
    needs_data = _top_needs()
    weeks_data = _sessions_by_week()
    gov_data = _children_by_governorate()

    recent_alerts = (
        Alert.objects.filter(is_read=False)
        .select_related('child')
        .order_by('-created_at')[:10]
    )
    audit_logs = AuditLog.objects.select_related('user').order_by('-timestamp')[:15]

    from apps.children.models import GOVERNORATES
    return render(request, 'dashboard/index.html', {
        'kpis': kpis,
        'recent_alerts': recent_alerts,
        'audit_logs': audit_logs,
        'need_types': NeedType.objects.all(),
        'governorate_choices': GOVERNORATES,
        'chart_status_labels': json.dumps(list(status_data.keys())),
        'chart_status_values': json.dumps(list(status_data.values())),
        'chart_needs_labels': json.dumps([n['name'] for n in needs_data]),
        'chart_needs_values': json.dumps([n['child_count'] for n in needs_data]),
        'chart_weeks_labels': json.dumps([w['week'] for w in weeks_data]),
        'chart_weeks_completed': json.dumps([w['completed'] for w in weeks_data]),
        'chart_weeks_missed': json.dumps([w['missed'] for w in weeks_data]),
        'chart_gov_labels': json.dumps([g['governorate'] for g in gov_data]),
        'chart_gov_values': json.dumps([g['count'] for g in gov_data]),
        'filters': {
            'date_from': date_from_str,
            'date_to': date_to_str,
            'governorate': governorate,
            'need': need_id,
        },
    })


# ── practitioner dashboard ─────────────────────────────────────────────────

@login_required
def practitioner_dashboard(request):
    user = request.user
    my_children = user.assigned_children.exclude(status='CLOSED')
    upcoming = TherapySession.objects.filter(
        practitioner=user, status='SCHEDULED'
    ).select_related('child').order_by('session_date')[:5]
    alerts = Alert.objects.filter(
        child__in=my_children, is_read=False
    ).select_related('child')[:5]
    return render(request, 'dashboard/practitioner.html', {
        'my_children': my_children,
        'upcoming': upcoming,
        'alerts': alerts,
    })


# ── CSV export ─────────────────────────────────────────────────────────────

@login_required
@coordinator_required
def export_children_csv(request):
    governorate = request.GET.get('governorate', '')
    need_id = request.GET.get('need', '')
    status_filter = request.GET.get('status', '')

    qs = Child.objects.prefetch_related('needs', 'assigned_practitioners').all()
    if governorate:
        qs = qs.filter(governorate=governorate)
    if need_id:
        qs = qs.filter(needs__id=need_id)
    if status_filter:
        qs = qs.filter(status=status_filter)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="children_export.csv"'
    response.write('\ufeff')  # BOM for Excel

    writer = csv.writer(response)
    writer.writerow([
        'ID', 'Prénom', 'Nom', 'Date de naissance', 'Genre',
        'Gouvernorat', 'Statut', 'Score priorité', 'Besoins',
        'Praticiens assignés', 'Créé le',
    ])
    for child in qs:
        writer.writerow([
            str(child.id),
            child.first_name,
            child.last_name,
            child.date_of_birth,
            child.get_gender_display(),
            child.get_governorate_display(),
            child.get_status_display(),
            child.priority_score or '',
            ', '.join(n.name for n in child.needs.all()),
            ', '.join(p.email for p in child.assigned_practitioners.all()),
            child.created_at.strftime('%Y-%m-%d'),
        ])

    AuditLog.objects.create(
        user=request.user,
        action='EXPORT_REPORT',
        target_model='Child',
        result='SUCCESS',
        ip_address=request.META.get('REMOTE_ADDR'),
    )
    return response


# ── PDF export (graceful fallback if reportlab not installed) ──────────────

@login_required
@coordinator_required
def export_pdf_report(request):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import (
            Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
        )
    except ImportError:
        return HttpResponse(
            'reportlab non installé. Installez-le avec: pip install reportlab',
            content_type='text/plain',
            status=501,
        )

    today = datetime.date.today()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle('t', parent=styles['Title'], fontSize=18, spaceAfter=12)
    h2_s = ParagraphStyle('h2', parent=styles['Heading2'], fontSize=13, spaceAfter=6)
    normal = styles['Normal']

    def make_table(data):
        t = Table(data, colWidths=[10 * cm, 5 * cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a3a5c')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1),
             [colors.white, colors.HexColor('#f0f2f5')]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))
        return t

    kpis = _get_kpis()
    story = [
        Paragraph('SpecialCare — Rapport de synthèse', title_s),
        Paragraph(f'Généré le {today.strftime("%d/%m/%Y")}', normal),
        Spacer(1, 0.5 * cm),
        Paragraph('Indicateurs clés', h2_s),
        make_table([
            ['Indicateur', 'Valeur'],
            ['Enfants actifs', str(kpis['active_children'])],
            ['Alertes HIGH non lues', str(kpis['high_alerts'])],
            ['Séances manquées ce mois', str(kpis['missed_sessions_this_month'])],
            ['Plans expirant dans 7 jours', str(kpis['expiring_plans'])],
        ]),
        Spacer(1, 0.5 * cm),
        Paragraph('Enfants par statut', h2_s),
        make_table(
            [['Statut', 'Nombre']] +
            [[k, str(v)] for k, v in _children_by_status().items()]
        ),
        Spacer(1, 0.5 * cm),
        Paragraph('Résumé des alertes', h2_s),
        make_table([
            ['Sévérité', 'Non lues'],
            ['HIGH', str(Alert.objects.filter(is_read=False, severity='HIGH').count())],
            ['MEDIUM', str(Alert.objects.filter(is_read=False, severity='MEDIUM').count())],
            ['LOW', str(Alert.objects.filter(is_read=False, severity='LOW').count())],
        ]),
    ]
    doc.build(story)
    buffer.seek(0)

    AuditLog.objects.create(
        user=request.user,
        action='EXPORT_REPORT',
        target_model='Child',
        result='SUCCESS',
        reason='PDF report',
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="specialcare_report_{today}.pdf"'
    )
    return response

# end of file


# ── CSV export ─────────────────────────────────────────────────────────────

@login_required
@coordinator_required
def export_children_csv(request):
    governorate = request.GET.get('governorate', '')
    need_id = request.GET.get('need', '')
    status_filter = request.GET.get('status', '')

    qs = Child.objects.prefetch_related('needs', 'assigned_practitioners').all()
    if governorate:
        qs = qs.filter(governorate=governorate)
    if need_id:
        qs = qs.filter(needs__id=need_id)
    if status_filter:
        qs = qs.filter(status=status_filter)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="children_export.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow([
        'ID', 'Prénom', 'Nom', 'Date de naissance', 'Genre',
        'Gouvernorat', 'Statut', 'Score priorité', 'Besoins',
        'Praticiens assignés', 'Créé le',
    ])
    for child in qs:
        writer.writerow([
            str(child.id), child.first_name, child.last_name,
            child.date_of_birth, child.get_gender_display(),
            child.get_governorate_display(), child.get_status_display(),
            child.priority_score or '',
            ', '.join(n.name for n in child.needs.all()),
            ', '.join(p.email for p in child.assigned_practitioners.all()),
            child.created_at.strftime('%Y-%m-%d'),
        ])
    AuditLog.objects.create(
        user=request.user, action='EXPORT_REPORT', target_model='Child',
        result='SUCCESS', ip_address=request.META.get('REMOTE_ADDR'),
    )
    return response


# ── PDF export ─────────────────────────────────────────────────────────────

@login_required
@coordinator_required
def export_pdf_report(request):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return HttpResponse(
            'reportlab non installé. Installez-le avec: pip install reportlab',
            content_type='text/plain', status=501,
        )

    today = datetime.date.today()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle('t', parent=styles['Title'], fontSize=18, spaceAfter=12)
    h2_s = ParagraphStyle('h2', parent=styles['Heading2'], fontSize=13, spaceAfter=6)

    def make_table(data):
        t = Table(data, colWidths=[10*cm, 5*cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a3a5c')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f2f5')]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))
        return t

    kpis = _get_kpis()
    story = [
        Paragraph('SpecialCare — Rapport de synthèse', title_s),
        Paragraph(f'Généré le {today.strftime("%d/%m/%Y")}', styles['Normal']),
        Spacer(1, 0.5*cm),
        Paragraph('Indicateurs clés', h2_s),
        make_table([
            ['Indicateur', 'Valeur'],
            ['Enfants actifs', str(kpis['active_children'])],
            ['Alertes HIGH non lues', str(kpis['high_alerts'])],
            ['Séances manquées ce mois', str(kpis['missed_sessions_this_month'])],
            ['Plans expirant dans 7 jours', str(kpis['expiring_plans'])],
        ]),
        Spacer(1, 0.5*cm),
        Paragraph('Enfants par statut', h2_s),
        make_table([['Statut', 'Nombre']] + [[k, str(v)] for k, v in _children_by_status().items()]),
        Spacer(1, 0.5*cm),
        Paragraph('Résumé des alertes', h2_s),
        make_table([
            ['Sévérité', 'Non lues'],
            ['HIGH', str(Alert.objects.filter(is_read=False, severity='HIGH').count())],
            ['MEDIUM', str(Alert.objects.filter(is_read=False, severity='MEDIUM').count())],
            ['LOW', str(Alert.objects.filter(is_read=False, severity='LOW').count())],
        ]),
    ]
    doc.build(story)
    buffer.seek(0)
    AuditLog.objects.create(
        user=request.user, action='EXPORT_REPORT', target_model='Child',
        result='SUCCESS', reason='PDF', ip_address=request.META.get('REMOTE_ADDR'),
    )
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="specialcare_report_{today}.pdf"'
    return response
