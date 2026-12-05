from django.contrib import admin

from .models import GuardianStudentLink, School, SchoolMembership, Student


class SuperuserOnlyAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(School)
class SchoolAdmin(SuperuserOnlyAdmin):
    list_display = ("name", "slug", "is_active", "created_at")
    search_fields = ("name", "slug")
    list_filter = ("is_active",)


@admin.register(SchoolMembership)
class SchoolMembershipAdmin(SuperuserOnlyAdmin):
    list_display = ("user", "school", "role", "is_active", "created_at")
    list_filter = ("role", "is_active", "school")
    search_fields = ("user__username", "user__email", "school__name")


@admin.register(Student)
class StudentAdmin(SuperuserOnlyAdmin):
    list_display = ("admission_number", "first_name", "last_name", "school", "grade", "section", "status", "user")
    list_filter = ("school", "status", "grade")
    search_fields = ("admission_number", "first_name", "last_name", "email")


@admin.register(GuardianStudentLink)
class GuardianStudentLinkAdmin(SuperuserOnlyAdmin):
    list_display = ("guardian", "student", "school", "relationship", "is_active")
    list_filter = ("school", "relationship", "is_active")
    search_fields = ("guardian__username", "guardian__email", "student__admission_number")
