from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.models import AuditLog
from apps.children.models import Child
from .models import TherapySession


def _log(request, action, target_model='TherapySession', target_id='', result='SUCCESS', reason=''):
    AuditLog.objects.create(
        user=request.user,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        result=result,
        reason=reason,
        ip_address=request.META.get('REMOTE_ADDR'),
    )


# ── list ───────────────────────────────────────────────────────────────────

@login_required
def session_list(request):
    user = request.user
    if user.is_admin or user.is_coordinator:
        qs = TherapySession.objects.select_related('child', 'practitioner', 'session_type').all()
    else:
        qs = TherapySession.objects.filter(practitioner=user).select_related('child', 'session_type')

    # filters (coordinator only)
    pract_filter = request.GET.get('practitioner', '')
    child_filter = request.GET.get('child', '')
    status_filter = request.GET.get('status', '')

    if pract_filter:
        qs = qs.filter(practitioner__id=pract_filter)
    if child_filter:
        qs = qs.filter(child__id=child_filter)
    if status_filter:
        qs = qs.filter(status=status_filter)

    from apps.accounts.models import User
    practitioners = User.objects.filter(role='PRACTITIONER') if (user.is_admin or user.is_coordinator) else []

    return render(request, 'sessions/list.html', {
        'sessions': qs,
        'status_choices': TherapySession.Status.choices,
        'practitioners': practitioners,
        'filters': {
            'practitioner': pract_filter,
            'child': child_filter,
            'status': status_filter,
        },
    })


# ── create ─────────────────────────────────────────────────────────────────

@login_required
def session_create(request):
    from apps.sessions.forms import TherapySessionForm
    user = request.user

    # FAILURE 2A: check child_id param for URL manipulation
    prefill_child_id = request.GET.get('child_id') or request.POST.get('child_id')
    if prefill_child_id and user.is_practitioner:
        try:
            target_child = Child.objects.get(pk=prefill_child_id)
            if target_child not in user.assigned_children.all():
                _log(request, 'ACCESS_DENIED', 'Child', prefill_child_id, 'FAILURE',
                     'Practitioner not assigned')
                return render(request, 'errors/403.html', {
                    'message': 'Vous n\'êtes pas assigné à cet enfant.',
                }, status=403)
        except (Child.DoesNotExist, ValueError):
            pass

    if request.method == 'POST':
        form = TherapySessionForm(request.POST, user=user)
        if form.is_valid():
            session = form.save(commit=False)

            # FAILURE 2A: double-check child assignment (POST manipulation)
            if user.is_practitioner and session.child not in user.assigned_children.all():
                _log(request, 'ACCESS_DENIED', 'Child', str(session.child.pk), 'FAILURE',
                     'Practitioner not assigned')
                return render(request, 'errors/403.html', {
                    'message': 'Vous n\'êtes pas assigné à cet enfant.',
                }, status=403)

            # FAILURE 2B: closed child
            if session.child.status == 'CLOSED':
                _log(request, 'CREATE_SESSION', 'TherapySession', '', 'FAILURE',
                     f'Tentative de séance sur dossier clôturé: {session.child}')
                form.add_error('child', 'Impossible de créer une séance pour un dossier clôturé.')
                return render(request, 'sessions/form.html', {'form': form, 'action': 'Créer'})

            if user.is_practitioner:
                session.practitioner = user
            session.save()
            _log(request, 'CREATE_SESSION', 'TherapySession', session.pk)
            messages.success(request, 'Séance créée avec succès.')
            return redirect('sessions:list')
        else:
            _log(request, 'CREATE_SESSION', 'TherapySession', '', 'FAILURE',
                 str(form.errors.as_text()))
    else:
        form = TherapySessionForm(user=user)

    return render(request, 'sessions/form.html', {'form': form, 'action': 'Créer'})


# ── detail ─────────────────────────────────────────────────────────────────

@login_required
def session_detail(request, pk):
    session = get_object_or_404(TherapySession, pk=pk)
    user = request.user
    if user.is_practitioner and session.practitioner != user:
        _log(request, 'ACCESS_DENIED', 'TherapySession', pk, 'FAILURE', 'Accès non autorisé')
        raise PermissionDenied
    return render(request, 'sessions/detail.html', {'session': session})


# ── update ─────────────────────────────────────────────────────────────────

@login_required
def session_update(request, pk):
    from apps.sessions.forms import TherapySessionForm
    session = get_object_or_404(TherapySession, pk=pk)
    user = request.user

    if user.is_practitioner and session.practitioner != user:
        _log(request, 'ACCESS_DENIED', 'TherapySession', pk, 'FAILURE', 'Accès non autorisé')
        raise PermissionDenied

    if request.method == 'POST':
        form = TherapySessionForm(request.POST, instance=session, user=user)
        if form.is_valid():
            updated = form.save()
            _log(request, 'UPDATE_SESSION', 'TherapySession', pk)

            # trigger missed sessions alert check
            if updated.status == 'MISSED':
                from apps.alerts.services import check_missed_sessions_alert
                check_missed_sessions_alert(updated.child_id)

            messages.success(request, 'Séance mise à jour.')
            return redirect('sessions:detail', pk=pk)
        else:
            _log(request, 'UPDATE_SESSION', 'TherapySession', pk, 'FAILURE',
                 str(form.errors.as_text()))
    else:
        form = TherapySessionForm(instance=session, user=user)

    return render(request, 'sessions/form.html', {
        'form': form,
        'action': 'Modifier',
        'session': session,
    })
