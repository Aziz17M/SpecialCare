from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from rest_framework.permissions import BasePermission


# ── DRF Permission Classes ──────────────────────────────────────────────────

class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_admin


class IsCoordinator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_coordinator


class IsAdminOrCoordinator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_admin or request.user.is_coordinator
        )


class IsPractitioner(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_practitioner


# ── View Decorators ─────────────────────────────────────────────────────────

def role_required(*roles):
    """Decorator that restricts a view to users with one of the given roles."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('accounts:login')
            if request.user.role not in roles:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def admin_required(view_func):
    return role_required('ADMIN')(view_func)


def coordinator_required(view_func):
    return role_required('COORDINATOR', 'ADMIN')(view_func)


def practitioner_required(view_func):
    return role_required('PRACTITIONER')(view_func)
