from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.contrib import messages

from apps.accounts.models import AuditLog


def _get_client_ip(request):
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def login_view(request):
    if request.user.is_authenticated:
        return _role_redirect(request.user)

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)

        if user:
            login(request, user)
            AuditLog.objects.create(
                user=user,
                action='LOGIN',
                result='SUCCESS',
                ip_address=_get_client_ip(request),
            )
            return _role_redirect(user)
        else:
            AuditLog.objects.create(
                action='LOGIN',
                result='FAILURE',
                reason=f'Failed login attempt for username: {username}',
                ip_address=_get_client_ip(request),
            )
            messages.error(request, 'Identifiants invalides.')

    return render(request, 'accounts/login.html')


def _role_redirect(user):
    if user.is_admin or user.is_coordinator:
        return redirect('dashboard:index')
    return redirect('dashboard:practitioner')


@login_required
def logout_view(request):
    AuditLog.objects.create(
        user=request.user,
        action='LOGOUT',
        result='SUCCESS',
        ip_address=_get_client_ip(request),
    )
    logout(request)
    return redirect('accounts:login')


# ── error handlers ─────────────────────────────────────────────────────────

def error_403(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def error_404(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def error_500(request):
    return render(request, 'errors/500.html', status=500)
