from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import SchoolMembership


class HasSchoolMembershipAndRole(BasePermission):
    message = "You do not have the required access to this school or action."

    def has_permission(self, request, view):
        school_id = request.headers.get("X-School-ID")
        if not school_id or not request.user or not request.user.is_authenticated:
            return False
        membership = SchoolMembership.objects.filter(
            user=request.user,
            school_id=school_id,
            school__is_active=True,
            is_active=True,
        ).first()
        if membership is None:
            return False
        if request.method in SAFE_METHODS:
            allowed_read_roles = getattr(
                view,
                "read_roles",
                {
                    SchoolMembership.Role.OWNER,
                    SchoolMembership.Role.ADMIN,
                    SchoolMembership.Role.PRINCIPAL,
                    SchoolMembership.Role.DEPARTMENT_HEAD,
                    SchoolMembership.Role.TEACHER,
                },
            )
            return membership.role in allowed_read_roles
        allowed_roles = getattr(
            view,
            "write_roles",
            {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL},
        )
        return membership.role in allowed_roles
