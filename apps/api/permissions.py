from rest_framework.permissions import BasePermission


class IsCoordinatorOrAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_coordinator or request.user.is_admin
        )


class IsPractitioner(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_practitioner


def api_error(code, message, field=None, status=403):
    from rest_framework.response import Response
    return Response(
        {'error': code, 'message': message, 'field': field},
        status=status,
    )
