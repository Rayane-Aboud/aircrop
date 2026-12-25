"""Role-based DRF permissions."""

from rest_framework.permissions import BasePermission

from .models import Role


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_super_admin)


class IsAgronomist(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_agronomist)


class IsFarmer(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_farmer)


class IsFleetUser(BasePermission):
    """Who may see and command drones: agronomists, flight operators, admins."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in (Role.AGRONOMIST, Role.OPERATOR, Role.SUPER_ADMIN)
        )


class IsAgronomistOrSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in (Role.AGRONOMIST, Role.SUPER_ADMIN)
        )
