from rest_framework.permissions import BasePermission


class IsBugFlowAdmin(BasePermission):
    message = "Only an Admin can change user roles."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "Admin")
