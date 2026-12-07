from django.contrib import admin
from django.urls import include, path

from core.auth import ThrottledObtainAuthToken
from core.views import HealthAPIView, ReadinessAPIView
from core.security import (SecureSchoolSignupAPIView, EmailVerificationAPIView, PasswordResetRequestAPIView, PasswordResetAPIView, StudentInvitationClaimAPIView, StaffInvitationClaimAPIView, VerificationResendAPIView)
from core.learning import StudentPortalAPIView, FamilyMessageAPIView, AssignmentListCreateAPIView, AssignmentDetailAPIView, AssignmentSubmissionAPIView, AssignmentGradeAPIView

urlpatterns = [
    path("health/", HealthAPIView.as_view(), name="health"),
    path("ready/", ReadinessAPIView.as_view(), name="readiness"),
    path("admin/", admin.site.urls),
    path("api/token/", ThrottledObtainAuthToken.as_view(), name="api-token"),
    path("api/signup/", SecureSchoolSignupAPIView.as_view(), name="api-signup"),
    path("api/account/verify/<str:token>/", EmailVerificationAPIView.as_view(), name="account-verify"),
    path("api/account/verification/resend/", VerificationResendAPIView.as_view(), name="account-verification-resend"),
    path("api/account/password-reset/request/", PasswordResetRequestAPIView.as_view(), name="account-password-reset-request"),
    path("api/account/password-reset/<str:token>/", PasswordResetAPIView.as_view(), name="account-password-reset"),
    path("api/student-invitations/claim/<str:token>/", StudentInvitationClaimAPIView.as_view(), name="student-invitation-claim"),
    path("api/staff-invitations/claim/<str:token>/", StaffInvitationClaimAPIView.as_view(), name="staff-invitation-claim"),
    path("api/student-portal/", StudentPortalAPIView.as_view(), name="student-portal"),
    path("api/family-messages/", FamilyMessageAPIView.as_view(), name="family-messages"),
    path("api/assignments/", AssignmentListCreateAPIView.as_view(), name="assignment-list-create"),
    path("api/assignments/<uuid:assignment_id>/", AssignmentDetailAPIView.as_view(), name="assignment-detail"),
    path("api/assignments/<uuid:assignment_id>/submissions/", AssignmentSubmissionAPIView.as_view(), name="assignment-submissions"),
    path("api/assignments/<uuid:assignment_id>/submissions/<uuid:submission_id>/grade/", AssignmentGradeAPIView.as_view(), name="assignment-grade"),
    path("api/institute-operations/", include("institute_ops.urls")),
    path("api/", include("core.urls")),
]
