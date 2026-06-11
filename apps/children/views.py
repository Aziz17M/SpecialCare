import csv
import io
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.accounts.permissions import coordinator_required
from apps.children.models import GOVERNORATES, Child, NeedType
from apps.children.services import compute_priority_score


# ── helpers ────────────────────────────────────────────────────────────────

VALID_GOVERNORATES = {k for k, _ in GOVERNORATES}


def _log(request, action, target_id='', result='SUCCESS', reason=''):
    AuditLog.objects.create(
        user=request.user,
        action=action,
        target_model='Child',
        target_id=str(target_id),
        result=result,
        reason=reason,
        ip_address=request.META.get('REMOTE_ADDR'),
    )


def _age_years(dob):
    today = timezone.now().date()
    return (today - dob).days / 365.25


# ── list ───────────────────────────────────────────────────────────────────

@login_required
def child_list(request):
    user = request.user
    if user.is_admin or user.is_coordinator:
        qs = Child.objects.prefetch_related('needs', 'assigned_practitioners').all()
    else:
        qs = user.assigned_children.prefetch_related('needs').all()

    # filters
    status_filter = request.GET.get('status', '')
    gov_filter = request.GET.get('governorate', '')
    need_filter = request.GET.get('need', '')
    pract_filter = request.GET.get('practitioner', '')

    if status_filter:
        qs = qs.filter(status=status_filter)
    if gov_filter:
        qs = qs.filter(governorate=gov_filter)
    if need_filter:
        qs = qs.filter(needs__id=need_filter)
    if pract_filter:
        qs = qs.filter(assigned_practitioners__id=pract_filter)

    qs = qs.order_by('-priority_score')

    from apps.accounts.models import User
    practitioners = User.objects.filter(role='PRACTITIONER')

    return render(request, 'children/list.html', {
        'children': qs,
        'status_choices': Child.Status.choices,
        'governorate_choices': GOVERNORATES,
        'need_types': NeedType.objects.all(),
        'practitioners': practitioners,
        'filters': {
            'status': status_filter,
            'governorate': gov_filter,
            'need': need_filter,
            'practitioner': pract_filter,
        },
    })


# ── detail ─────────────────────────────────────────────────────────────────

@login_required
def child_detail(request, pk):
    child = get_object_or_404(Child, pk=pk)
    user = request.user

    if user.is_practitioner and child not in user.assigned_children.all():
        _log(request, 'ACCESS_DENIED', pk, 'FAILURE', 'Praticien non assigné à cet enfant')
        raise PermissionDenied

    _log(request, 'VIEW_CHILD', pk)
    _, breakdown = compute_priority_score(child)

    sessions = child.therapy_sessions.select_related('practitioner', 'session_type').order_by('-session_date')
    plans = child.intervention_plans.select_related('created_by', 'validated_by').order_by('-created_at')
    alerts = child.alerts.order_by('-created_at')
    audit_logs = AuditLog.objects.filter(target_model='Child', target_id=str(pk)).order_by('-timestamp')

    active_tab = request.GET.get('tab', 'profile')

    return render(request, 'children/detail.html', {
        'child': child,
        'breakdown': breakdown,
        'sessions': sessions,
        'plans': plans,
        'alerts': alerts,
        'audit_logs': audit_logs,
        'active_tab': active_tab,
        'can_see_audit': user.is_admin or user.is_coordinator,
    })


# ── create ─────────────────────────────────────────────────────────────────

@login_required
@coordinator_required
def child_create(request):
    from apps.children.forms import ChildForm
    if request.method == 'POST':
        form = ChildForm(request.POST)
        if form.is_valid():
            child = form.save(commit=False)
            child.created_by = request.user
            child.status = Child.Status.NEW
            child.save()
            form.save_m2m()
            # notify any practitioners assigned at creation
            from apps.alerts.services import notify_practitioner_assigned
            for practitioner in child.assigned_practitioners.all():
                notify_practitioner_assigned(child, practitioner, request.user)
            _log(request, 'CREATE_CHILD', child.pk)
            messages.success(request, f'Enfant {child} créé avec succès.')
            return redirect('children:detail', pk=child.pk)
        else:
            _log(request, 'CREATE_CHILD', '', 'FAILURE',
                 str(form.errors.as_text()))
    else:
        form = ChildForm()
    return render(request, 'children/form.html', {'form': form, 'action': 'Créer'})


# ── update + status transitions ────────────────────────────────────────────

@login_required
def child_update(request, pk):
    # FAILURE 1B: practitioner blocked
    if request.user.is_practitioner:
        _log(request, 'ACCESS_DENIED', pk, 'FAILURE',
             'Praticien a tenté d\'accéder à ChildUpdateView')
        raise PermissionDenied

    from apps.children.forms import ChildForm
    child = get_object_or_404(Child, pk=pk)

    if request.method == 'POST':
        # ── status transition buttons ──────────────────────────────────────
        transition = request.POST.get('transition')
        if transition:
            return _handle_transition(request, child, transition)

        # ── regular form save ──────────────────────────────────────────────
        form = ChildForm(request.POST, instance=child)
        if form.is_valid():
            # capture practitioners before save to detect new assignments
            practitioners_before = set(child.assigned_practitioners.values_list('pk', flat=True))
            form.save()
            practitioners_after = set(child.assigned_practitioners.values_list('pk', flat=True))
            newly_assigned = practitioners_after - practitioners_before

            if newly_assigned:
                from apps.accounts.models import User
                from apps.alerts.services import notify_practitioner_assigned
                for pract_pk in newly_assigned:
                    try:
                        practitioner = User.objects.get(pk=pract_pk)
                        notify_practitioner_assigned(child, practitioner, request.user)
                    except User.DoesNotExist:
                        pass

            _log(request, 'UPDATE_CHILD', pk)
            messages.success(request, 'Profil mis à jour.')
            return redirect('children:detail', pk=pk)
        else:
            _log(request, 'UPDATE_CHILD', pk, 'FAILURE', str(form.errors.as_text()))
    else:
        form = ChildForm(instance=child)

    return render(request, 'children/form.html', {
        'form': form,
        'action': 'Modifier',
        'child': child,
        'transitions': _available_transitions(child),
    })


def _available_transitions(child):
    s = child.status
    t = []
    if s == 'NEW':
        t.append(('start_eval', 'Démarrer l\'évaluation', 'primary'))
    if s == 'UNDER_EVALUATION':
        t.append(('activate_plan', 'Activer le plan', 'success'))
    if s == 'PLAN_ACTIVE':
        t.append(('start_followup', 'Passer en suivi', 'info'))
    if s == 'IN_FOLLOW_UP':
        t.append(('close', 'Clôturer le dossier', 'danger'))
    if s not in ('SUSPENDED', 'CLOSED'):
        t.append(('suspend', 'Suspendre', 'warning'))
    return t


def _handle_transition(request, child, transition):
    pk = child.pk
    if transition == 'start_eval' and child.status == 'NEW':
        child.status = 'UNDER_EVALUATION'
        child.save()
        _log(request, 'STATUS_TRANSITION', pk, reason='NEW → UNDER_EVALUATION')
        messages.success(request, 'Statut mis à jour : En évaluation.')

    elif transition == 'activate_plan' and child.status == 'UNDER_EVALUATION':
        # FAILURE 1B: no validated plan
        has_validated = child.intervention_plans.filter(status='VALIDATED').exists()
        if not has_validated:
            _log(request, 'VALIDATION_FAILED', pk, 'FAILURE',
                 'Tentative d\'activation sans plan validé')
            messages.error(request,
                'Impossible d\'activer le plan : aucun plan d\'intervention validé n\'existe pour cet enfant.')
            return redirect('children:update', pk=pk)
        child.status = 'PLAN_ACTIVE'
        child.save()
        _log(request, 'STATUS_TRANSITION', pk, reason='UNDER_EVALUATION → PLAN_ACTIVE')
        messages.success(request, 'Statut mis à jour : Plan actif.')

    elif transition == 'start_followup' and child.status == 'PLAN_ACTIVE':
        child.status = 'IN_FOLLOW_UP'
        child.save()
        _log(request, 'STATUS_TRANSITION', pk, reason='PLAN_ACTIVE → IN_FOLLOW_UP')
        messages.success(request, 'Statut mis à jour : En suivi.')

    elif transition == 'close' and child.status == 'IN_FOLLOW_UP':
        child.status = 'CLOSED'
        child.save()
        _log(request, 'STATUS_TRANSITION', pk, reason='IN_FOLLOW_UP → CLOSED')
        messages.success(request, 'Dossier clôturé.')

    elif transition == 'suspend' and child.status not in ('SUSPENDED', 'CLOSED'):
        child.status = 'SUSPENDED'
        child.save()
        _log(request, 'STATUS_TRANSITION', pk, reason=f'{child.status} → SUSPENDED')
        messages.warning(request, 'Dossier suspendu.')

    return redirect('children:detail', pk=pk)


# ── bulk import ────────────────────────────────────────────────────────────

REQUIRED_COLUMNS = {'first_name', 'last_name', 'date_of_birth', 'gender', 'governorate', 'needs'}


@login_required
@coordinator_required
def child_bulk_import(request):
    if request.method != 'POST':
        return render(request, 'children/bulk_import.html')

    csv_file = request.FILES.get('csv_file')
    if not csv_file:
        messages.error(request, 'Veuillez sélectionner un fichier CSV.')
        return render(request, 'children/bulk_import.html')

    try:
        decoded = csv_file.read().decode('utf-8-sig')
    except UnicodeDecodeError:
        messages.error(request, 'Encodage invalide. Utilisez UTF-8.')
        return render(request, 'children/bulk_import.html')

    reader = csv.DictReader(io.StringIO(decoded))

    # check required columns
    if not reader.fieldnames:
        messages.error(request, 'Fichier CSV vide ou invalide.')
        return render(request, 'children/bulk_import.html')

    actual_cols = {c.strip().lower() for c in reader.fieldnames}
    missing = REQUIRED_COLUMNS - actual_cols
    if missing:
        messages.error(request, f'Colonnes manquantes : {", ".join(sorted(missing))}')
        return render(request, 'children/bulk_import.html')

    need_map = {n.name.lower(): n for n in NeedType.objects.all()}
    imported, errors = 0, []

    for row_num, row in enumerate(reader, start=2):
        row_errors = []
        row = {k.strip().lower(): v.strip() for k, v in row.items() if k}

        # date_of_birth
        try:
            dob = date.fromisoformat(row.get('date_of_birth', ''))
        except ValueError:
            row_errors.append('Format de date invalide (attendu YYYY-MM-DD)')
            dob = None

        if dob:
            age = (date.today() - dob).days / 365.25
            if age < 0 or age > 18:
                row_errors.append(f'Âge hors limites ({age:.1f} ans)')
                dob = None

        # governorate
        gov = row.get('governorate', '').lower()
        if gov not in VALID_GOVERNORATES:
            row_errors.append(f'Gouvernorat inconnu : "{row.get("governorate")}"')
            gov = None

        # gender
        gender = row.get('gender', '').upper()
        if gender not in ('M', 'F'):
            row_errors.append(f'Genre invalide : "{row.get("gender")}" (attendu M ou F)')
            gender = None

        # needs
        raw_needs = [n.strip().lower() for n in row.get('needs', '').split(',') if n.strip()]
        resolved_needs, bad_needs = [], []
        for n in raw_needs:
            if n in need_map:
                resolved_needs.append(need_map[n])
            else:
                bad_needs.append(n)
        if bad_needs:
            row_errors.append(f'Besoins inconnus : {", ".join(bad_needs)}')
        if not resolved_needs and not bad_needs:
            row_errors.append('Au moins un besoin est requis')

        if row_errors:
            reason = ' | '.join(row_errors)
            errors.append({
                'row': row_num,
                'first_name': row.get('first_name', ''),
                'last_name': row.get('last_name', ''),
                'reason': reason,
            })
            AuditLog.objects.create(
                user=request.user,
                action='BULK_IMPORT_ROW_FAILED',
                target_model='Child',
                target_id=f'row_{row_num}',
                result='FAILURE',
                reason=reason,
                ip_address=request.META.get('REMOTE_ADDR'),
            )
            continue

        child = Child.objects.create(
            first_name=row['first_name'],
            last_name=row['last_name'],
            date_of_birth=dob,
            gender=gender,
            governorate=gov,
            status=Child.Status.NEW,
            created_by=request.user,
        )
        child.needs.set(resolved_needs)
        _log(request, 'CREATE_CHILD', child.pk)
        imported += 1

    return render(request, 'children/import_result.html', {
        'imported': imported,
        'errors': errors,
        'total': imported + len(errors),
    })


@login_required
@coordinator_required
def child_bulk_import_errors_csv(request):
    """Download error report as CSV (passed via session)."""
    errors = request.session.pop('import_errors', [])
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="import_errors.csv"'
    writer = csv.writer(response)
    writer.writerow(['Ligne', 'Prénom', 'Nom', 'Raison'])
    for e in errors:
        writer.writerow([e['row'], e['first_name'], e['last_name'], e['reason']])
    return response
