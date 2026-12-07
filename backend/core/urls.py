from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .portfolio import StudentPortfolioAPIView
from .views import (
    AcademicYearViewSet, CampusViewSet, DepartmentViewSet, StaffProfileViewSet, OperationalRecordViewSet, AcademicPeriodAPIView, AdmissionApplicationViewSet, AssessmentViewSet, BulkAttendanceAPIView, BulkGradeEntryAPIView, GradingScaleAPIView, OfficialReportCardAPIView, OfficialReportCardTransitionAPIView, ReportCardSubjectCommentAPIView, ReportCardSummaryAPIView,
    AttendanceRecordViewSet, AuditEventViewSet, ClassEnrollmentViewSet,
    ClassSubjectViewSet, FeeInvoiceViewSet, FeePaymentViewSet, GradeEntryViewSet,
    GuardianViewSet, GuardianAccountLinkAPIView, GuardianPortalAPIView, MySchoolsAPIView, SchoolClassViewSet,
    SchoolNotificationViewSet, StudentGuardianViewSet, SchoolAnnouncementViewSet,
    StudentViewSet, SubjectViewSet, TimetableSlotViewSet, LogoutAPIView,
)

router = DefaultRouter()
router.register("operations", OperationalRecordViewSet, basename="operational-record")
router.register("students", StudentViewSet, basename="student")
router.register("admissions", AdmissionApplicationViewSet, basename="admission")
router.register("guardians", GuardianViewSet, basename="guardian")
router.register("student-guardians", StudentGuardianViewSet, basename="student-guardian")
router.register("campuses", CampusViewSet, basename="campus")
router.register("staff", StaffProfileViewSet, basename="staff-profile")
router.register("departments", DepartmentViewSet, basename="department")
router.register("academic-years", AcademicYearViewSet, basename="academic-year")
router.register("classes", SchoolClassViewSet, basename="school-class")
router.register("subjects", SubjectViewSet, basename="subject")
router.register("class-subjects", ClassSubjectViewSet, basename="class-subject")
router.register("timetable", TimetableSlotViewSet, basename="timetable-slot")
router.register("enrollments", ClassEnrollmentViewSet, basename="class-enrollment")
router.register("attendance", AttendanceRecordViewSet, basename="attendance")
router.register("assessments", AssessmentViewSet, basename="assessment")
router.register("grades", GradeEntryViewSet, basename="grade-entry")
router.register("fee-invoices", FeeInvoiceViewSet, basename="fee-invoice")
router.register("fee-payments", FeePaymentViewSet, basename="fee-payment")
router.register("notifications", SchoolNotificationViewSet, basename="school-notification")
router.register("announcements", SchoolAnnouncementViewSet, basename="school-announcement")
router.register("audit-events", AuditEventViewSet, basename="audit-event")

from .security import StudentInvitationCreateAPIView, StaffInvitationCreateAPIView

urlpatterns = [
    path("logout/", LogoutAPIView.as_view(), name="api-logout"),
    path("schools/", MySchoolsAPIView.as_view(), name="my-schools"),
    path("students/<uuid:student_id>/invite/", StudentInvitationCreateAPIView.as_view(), name="student-invite"),
    path("staff/<uuid:staff_id>/invite/", StaffInvitationCreateAPIView.as_view(), name="staff-invite"),
    path("guardian-portal/", GuardianPortalAPIView.as_view(), name="guardian-portal"),
    path("student-portfolio/", StudentPortfolioAPIView.as_view(), name="student-portfolio"),
    path("student-portfolio/<str:kind>/<uuid:record_id>/", StudentPortfolioAPIView.as_view(), name="student-portfolio-detail"),
    path("guardians/<uuid:guardian_id>/link-account/", GuardianAccountLinkAPIView.as_view(), name="guardian-link-account"),
    path("attendance/bulk/", BulkAttendanceAPIView.as_view(), name="attendance-bulk"),
    path("grades/bulk/", BulkGradeEntryAPIView.as_view(), name="grades-bulk"),
    path("report-cards/", ReportCardSummaryAPIView.as_view(), name="report-card-summaries"),
    path("academic-periods/", AcademicPeriodAPIView.as_view(), name="academic-periods"),
    path("grading-scales/", GradingScaleAPIView.as_view(), name="grading-scales"),
    path("official-report-cards/", OfficialReportCardAPIView.as_view(), name="official-report-cards"),
    path("official-report-cards/<uuid:report_card_id>/transition/", OfficialReportCardTransitionAPIView.as_view(), name="official-report-card-transition"),
    path("official-report-cards/<uuid:report_card_id>/subjects/<uuid:subject_row_id>/comment/", ReportCardSubjectCommentAPIView.as_view(), name="official-report-card-subject-comment"),
    path("", include(router.urls)),
]
