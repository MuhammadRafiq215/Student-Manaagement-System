from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcademicYearViewSet, AdmissionApplicationViewSet, AssessmentViewSet, BulkAttendanceAPIView, BulkGradeEntryAPIView, ReportCardSummaryAPIView,
    AttendanceRecordViewSet, AuditEventViewSet, ClassEnrollmentViewSet,
    ClassSubjectViewSet, FeeInvoiceViewSet, FeePaymentViewSet, GradeEntryViewSet,
    GuardianViewSet, GuardianAccountLinkAPIView, GuardianPortalAPIView, MySchoolsAPIView, SchoolClassViewSet,
    SchoolNotificationViewSet, StaffProfileViewSet, StudentGuardianViewSet, SchoolAnnouncementViewSet,
    StudentViewSet, SubjectViewSet, TimetableSlotViewSet,
)

router = DefaultRouter()
router.register("students", StudentViewSet, basename="student")
router.register("admissions", AdmissionApplicationViewSet, basename="admission")
router.register("guardians", GuardianViewSet, basename="guardian")
router.register("student-guardians", StudentGuardianViewSet, basename="student-guardian")
router.register("academic-years", AcademicYearViewSet, basename="academic-year")
router.register("classes", SchoolClassViewSet, basename="school-class")
router.register("subjects", SubjectViewSet, basename="subject")
router.register("class-subjects", ClassSubjectViewSet, basename="class-subject")
router.register("timetable", TimetableSlotViewSet, basename="timetable-slot")
router.register("enrollments", ClassEnrollmentViewSet, basename="class-enrollment")
router.register("attendance", AttendanceRecordViewSet, basename="attendance")
router.register("assessments", AssessmentViewSet, basename="assessment")
router.register("grades", GradeEntryViewSet, basename="grade-entry")
router.register("staff", StaffProfileViewSet, basename="staff-profile")
router.register("fee-invoices", FeeInvoiceViewSet, basename="fee-invoice")
router.register("fee-payments", FeePaymentViewSet, basename="fee-payment")
router.register("notifications", SchoolNotificationViewSet, basename="school-notification")
router.register("announcements", SchoolAnnouncementViewSet, basename="school-announcement")
router.register("audit-events", AuditEventViewSet, basename="audit-event")

urlpatterns = [
    path("schools/", MySchoolsAPIView.as_view(), name="my-schools"),
    path("guardian-portal/", GuardianPortalAPIView.as_view(), name="guardian-portal"),
    path("guardians/<uuid:guardian_id>/link-account/", GuardianAccountLinkAPIView.as_view(), name="guardian-link-account"),
    path("attendance/bulk/", BulkAttendanceAPIView.as_view(), name="attendance-bulk"),
    path("grades/bulk/", BulkGradeEntryAPIView.as_view(), name="grades-bulk"),
    path("report-cards/", ReportCardSummaryAPIView.as_view(), name="report-card-summaries"),
    path("", include(router.urls)),
]
