from django.contrib import admin

from .models import Campus, Department, School, SchoolMembership, Student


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
    list_display = ("admission_number", "first_name", "last_name", "school", "grade", "section", "status")
    list_filter = ("school", "status", "grade")
    search_fields = ("admission_number", "first_name", "last_name", "email")

from .models import (
    AcademicYear, AdmissionApplication, Assessment, AttendanceRecord, AuditEvent, Campus,
    ClassEnrollment, ClassSubject, FeeInvoice, FeePayment, GradeEntry, Guardian,
    SchoolClass, SchoolNotification, SchoolAnnouncement, StaffProfile, StudentGuardian, Subject, TimetableSlot,
)

for model in (
    Campus, Department, AcademicYear, AdmissionApplication, Assessment, AttendanceRecord, AuditEvent,
    ClassEnrollment, ClassSubject, FeeInvoice, FeePayment, GradeEntry, Guardian,
    SchoolClass, SchoolNotification, SchoolAnnouncement, StaffProfile, StudentGuardian, Subject, TimetableSlot,
):
    admin.site.register(model, SuperuserOnlyAdmin)
