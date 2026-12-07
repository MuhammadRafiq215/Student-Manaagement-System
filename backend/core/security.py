import hashlib
import secrets
from datetime import timedelta
from html import escape

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import AccountActionToken, AuditEvent, School, SchoolMembership, Student, StaffProfile


def _new_action_token(purpose, *, user=None, student=None, staff_profile=None, school=None, invited_role="", hours=24):
    if user is not None:
        AccountActionToken.objects.filter(user=user, purpose=purpose, consumed_at__isnull=True).delete()
    if student is not None:
        AccountActionToken.objects.filter(student=student, purpose=purpose, consumed_at__isnull=True).delete()
    if staff_profile is not None:
        AccountActionToken.objects.filter(staff_profile=staff_profile, purpose=purpose, consumed_at__isnull=True).delete()
    raw = secrets.token_urlsafe(32)
    record = AccountActionToken.objects.create(
        purpose=purpose,
        user=user,
        student=student,
        staff_profile=staff_profile,
        school=school,
        invited_role=invited_role,
        token_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        expires_at=timezone.now() + timedelta(hours=hours),
    )
    return raw, record


def _valid_token(raw, purpose):
    if not raw or len(raw) > 200:
        return None
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return AccountActionToken.objects.select_related("user", "student", "staff_profile", "staff_profile__campus", "school").filter(
        token_hash=digest,
        purpose=purpose,
        consumed_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).first()


def _email_ready():
    return bool(settings.EMAIL_HOST) or settings.EMAIL_BACKEND.endswith("console.EmailBackend")


def _send_action_email(subject, body, recipient):
    if not _email_ready():
        raise RuntimeError("Email delivery is not configured. Set EMAIL_HOST and DEFAULT_FROM_EMAIL before enabling account emails.")
    try:
        sent = send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False)
    except Exception as exc:
        raise RuntimeError("The account email could not be delivered.") from exc
    if sent != 1:
        raise RuntimeError("The account email could not be delivered.")


def _page(title, message, *, form="", success=False):
    accent = "#0e9f91" if success else "#5368e8"
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · Northstar</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;
font-family:Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;
background:linear-gradient(135deg,#f1f4ff,#f8f4ff 55%,#eaf9f5);color:#1d2946}}
main{{width:min(100%,520px);background:#fff;border:1px solid #e2e8f4;border-radius:22px;
padding:32px;box-shadow:0 20px 60px rgba(30,45,88,.12)}}
.brand{{font-weight:850;letter-spacing:.14em;color:#5368e8;font-size:13px}}
h1{{font-size:26px;margin:20px 0 10px}}p{{color:#65718a;line-height:1.65}}
label{{display:block;font-size:13px;font-weight:700;margin:16px 0 7px}}
input{{width:100%;padding:13px 14px;border:1px solid #d9e0ef;border-radius:11px;font-size:15px}}
button{{margin-top:20px;width:100%;padding:14px;border:0;border-radius:11px;color:white;
font-size:15px;font-weight:750;background:linear-gradient(100deg,#5368e8,#8759d9);cursor:pointer}}
small{{display:block;color:#7a859a;margin-top:16px}}
</style></head><body><main><div class="brand">✦ NORTHSTAR</div><h1>{escape(title)}</h1>
<p>{escape(message)}</p>{form}<small>If you did not expect this message, you can safely close this page.</small></main></body></html>"""
    return HttpResponse(html)


class SecureSchoolSignupAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    @transaction.atomic
    def post(self, request):
        User = get_user_model()
        username = str(request.data.get("username", "")).strip()
        email = str(request.data.get("email", "")).strip().lower()
        password = str(request.data.get("password", ""))
        school_name = str(request.data.get("school_name", "")).strip()
        errors = {}
        if not username or len(username) > 150:
            errors["username"] = "Enter a username of 150 characters or fewer."
        elif User.objects.filter(username__iexact=username).exists():
            errors["username"] = "That username is already in use."
        try:
            validate_email(email)
        except ValidationError:
            errors["email"] = "Enter a valid email address."
        if email and User.objects.filter(email__iexact=email).exists():
            errors["email"] = "That email address is already registered."
        if not school_name or len(school_name) > 180:
            errors["school_name"] = "Enter a school name of 180 characters or fewer."
        try:
            validate_password(password)
        except ValidationError as exc:
            errors["password"] = list(exc.messages)
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        if not _email_ready():
            return Response(
                {"detail": "School registration is temporarily unavailable because email verification has not been configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        user = User.objects.create_user(username=username, email=email, password=password, is_active=False)
        base_slug = __import__("django.utils.text", fromlist=["slugify"]).slugify(school_name)[:80] or "school"
        school = School.objects.create(name=school_name, slug=f"{base_slug}-{secrets.token_hex(4)}")
        SchoolMembership.objects.create(user=user, school=school, role=SchoolMembership.Role.OWNER)
        raw, _ = _new_action_token(AccountActionToken.Purpose.EMAIL_VERIFICATION, user=user, school=school, hours=24)
        verify_url = request.build_absolute_uri(reverse("account-verify", kwargs={"token": raw}))
        try:
            _send_action_email(
                "Verify your Northstar school account",
                f"Hello {username},\n\nVerify your email and activate your Northstar school-owner account using this link (valid for 24 hours):\n{verify_url}\n\nIf you did not create this account, ignore this email.",
                email,
            )
        except RuntimeError:
            return Response(
                {"detail": "Your school workspace is reserved but the verification email could not be delivered. Configure email delivery and request a new verification link."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {"detail": "Your school workspace is reserved. Check your email to verify the address and activate the owner account."},
            status=status.HTTP_202_ACCEPTED,
        )


class EmailVerificationAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, token):
        if _valid_token(token, AccountActionToken.Purpose.EMAIL_VERIFICATION) is None:
            return _page("Verification link unavailable", "This link is invalid, expired or has already been used.")
        form = '<form method="post"><button type="submit">Verify my email address</button></form>'
        return _page("Confirm your email", "Select the button below to activate your Northstar school-owner account.", form=form)

    @transaction.atomic
    def post(self, request, token):
        record = _valid_token(token, AccountActionToken.Purpose.EMAIL_VERIFICATION)
        if record is None or record.user_id is None:
            return _page("Verification link unavailable", "This link is invalid, expired or has already been used.")
        record = AccountActionToken.objects.select_for_update().select_related("user").get(pk=record.pk)
        if record.consumed_at or record.expires_at <= timezone.now():
            return _page("Verification link unavailable", "This link is invalid, expired or has already been used.")
        record.user.is_active = True
        record.user.save(update_fields=["is_active"])
        record.consumed_at = timezone.now()
        record.save(update_fields=["consumed_at"])
        return _page("Email verified", "Your Northstar account is now active. You can return to the school sign-in page.", success=True)


class VerificationResendAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email_verification"

    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        User = get_user_model()
        user = User.objects.filter(email__iexact=email, is_active=False).order_by("pk").first() if email else None
        if user and _email_ready():
            raw, _ = _new_action_token(AccountActionToken.Purpose.EMAIL_VERIFICATION, user=user, hours=24)
            verify_url = request.build_absolute_uri(reverse("account-verify", kwargs={"token": raw}))
            try:
                _send_action_email(
                    "Verify your Northstar school account",
                    f"Use this one-time link within 24 hours to verify your email and activate your Northstar account:\\n{verify_url}\\n\\nIf you did not request this, ignore this email.",
                    user.email,
                )
            except RuntimeError:
                pass
        return Response({"detail": "If an unverified account matches that email, a new verification link will be sent."}, status=202)


class PasswordResetRequestAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        User = get_user_model()
        user = User.objects.filter(email__iexact=email, is_active=True).order_by("pk").first() if email else None
        if user and _email_ready():
            raw, _ = _new_action_token(AccountActionToken.Purpose.PASSWORD_RESET, user=user, hours=1)
            reset_url = request.build_absolute_uri(reverse("account-password-reset", kwargs={"token": raw}))
            try:
                _send_action_email(
                    "Reset your Northstar password",
                    f"Use this one-time link within one hour to reset your password:\n{reset_url}\n\nIf you did not request this, ignore this email.",
                    user.email,
                )
            except RuntimeError:
                # Keep the response identical for known and unknown email addresses.
                pass
        return Response({"detail": "If an active account matches that email, password-reset instructions will be sent."})


class PasswordResetAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def get(self, request, token):
        if _valid_token(token, AccountActionToken.Purpose.PASSWORD_RESET) is None:
            return _page("Reset link unavailable", "This password-reset link is invalid, expired or has already been used.")
        form = f"""<form method="post"><label for="password">New password</label>
<input id="password" name="password" type="password" minlength="8" required autocomplete="new-password">
<label for="confirm_password">Confirm new password</label>
<input id="confirm_password" name="confirm_password" type="password" minlength="8" required autocomplete="new-password">
<button type="submit">Update password</button></form>"""
        return _page("Choose a new password", "Create a new password for your Northstar account.", form=form)

    def post(self, request, token):
        record = _valid_token(token, AccountActionToken.Purpose.PASSWORD_RESET)
        if record is None or record.user_id is None:
            return _page("Reset link unavailable", "This password-reset link is invalid, expired or has already been used.")
        password = str(request.data.get("password", ""))
        confirmation = str(request.data.get("confirm_password", ""))
        if password != confirmation:
            return _page("Passwords do not match", "Please go back and enter the same password in both fields.")
        try:
            validate_password(password, user=record.user)
        except ValidationError as exc:
            return _page("Choose a stronger password", " ".join(exc.messages))
        with transaction.atomic():
            record = AccountActionToken.objects.select_for_update().select_related("user").get(pk=record.pk)
            if record.consumed_at or record.expires_at <= timezone.now():
                return _page("Reset link unavailable", "This password-reset link is invalid, expired or has already been used.")
            record.user.set_password(password)
            record.user.save(update_fields=["password"])
            record.consumed_at = timezone.now()
            record.save(update_fields=["consumed_at"])
            # Revoke existing API tokens so other sessions cannot continue using the old credential.
            from rest_framework.authtoken.models import Token
            Token.objects.filter(user=record.user).delete()
        return _page("Password updated", "Your password has been changed. Sign in again using your new password.", success=True)


class StaffInvitationCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "student_invite"

    @transaction.atomic
    def post(self, request, staff_id):
        school_id = request.headers.get("X-School-ID")
        membership = SchoolMembership.objects.filter(
            user=request.user, school_id=school_id, is_active=True,
            school__is_active=True,
            role__in=[SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN],
        ).select_related("school").first()
        if membership is None:
            return Response({"detail": "Only school owners and administrators can invite staff."}, status=403)
        staff = StaffProfile.objects.select_for_update().select_related("campus").filter(
            pk=staff_id, school=membership.school, is_active=True
        ).first()
        if staff is None:
            return Response({"detail": "Active staff profile not found in this school."}, status=404)
        if not staff.email.strip():
            return Response({"detail": "Add the staff member's verified work email before sending an invitation."}, status=400)
        if staff.user_id:
            return Response({"detail": "This staff profile already has an active account link."}, status=409)
        role = str(request.data.get("role", SchoolMembership.Role.TEACHER)).strip().lower()
        allowed_roles = {
            SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL,
            SchoolMembership.Role.DEPARTMENT_HEAD, SchoolMembership.Role.TEACHER,
        }
        if role not in allowed_roles:
            return Response({"detail": "Choose teacher, department head, principal or administrator access."}, status=400)
        if role in {SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL} and membership.role != SchoolMembership.Role.OWNER:
            return Response({"detail": "Only the school owner can invite a principal or another administrator."}, status=403)
        if role == SchoolMembership.Role.DEPARTMENT_HEAD and staff.department_record_id is None:
            return Response({"detail": "Assign this staff profile to a department before inviting a department head."}, status=400)
        if get_user_model().objects.filter(email__iexact=staff.email).exists():
            return Response({"detail": "An account already uses this email. Ask the owner to review the existing account."}, status=409)
        if not _email_ready():
            return Response({"detail": "Staff invitations are unavailable until school email delivery is configured."}, status=503)
        raw, _ = _new_action_token(
            AccountActionToken.Purpose.STAFF_INVITATION,
            staff_profile=staff, school=membership.school, invited_role=role, hours=48,
        )
        invite_url = request.build_absolute_uri(reverse("staff-invitation-claim", kwargs={"token": raw}))
        try:
            _send_action_email(
                "Your Northstar staff account invitation",
                f"Hello {staff.full_name},\n\n{membership.school.name} has invited you to activate a Northstar staff account with the role: {role}. Use this one-time link within 48 hours:\n{invite_url}\n\nThis invitation is tied to the work email address recorded by your school.",
                staff.email,
            )
        except RuntimeError:
            return Response({"detail": "The staff invitation could not be delivered. Check the school's email configuration and try again."}, status=503)
        AuditEvent.objects.create(
            school=membership.school, actor=request.user, action="staff_invitation_sent",
            object_type="StaffProfile", object_id=str(staff.pk),
            details={"role": role, "campus_id": str(staff.campus_id) if staff.campus_id else None},
        )
        return Response({"detail": "A one-time staff activation invitation has been sent to the recorded work email."}, status=202)


class StaffInvitationClaimAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "student_invite"

    def get(self, request, token):
        record = _valid_token(token, AccountActionToken.Purpose.STAFF_INVITATION)
        if record is None or record.staff_profile_id is None:
            return _page("Invitation unavailable", "This invitation is invalid, expired or has already been used.")
        staff = record.staff_profile
        form = """<form method="post"><label for="username">Choose a username</label>
<input id="username" name="username" minlength="3" maxlength="150" required autocomplete="username">
<label for="password">Create a password</label><input id="password" name="password" type="password" required autocomplete="new-password">
<label for="confirm_password">Confirm password</label><input id="confirm_password" name="confirm_password" type="password" required autocomplete="new-password">
<button type="submit">Activate my staff account</button></form>"""
        return _page(
            "Activate your Northstar staff account",
            f"Welcome {staff.full_name}. This one-time invitation is tied to the work email address recorded by your school ({staff.email}). Your school has assigned the role {record.invited_role}.",
            form=form,
        )

    @transaction.atomic
    def post(self, request, token):
        record = _valid_token(token, AccountActionToken.Purpose.STAFF_INVITATION)
        if record is None or record.staff_profile_id is None or record.school_id is None:
            return _page("Invitation unavailable", "This invitation is invalid, expired or has already been used.")
        record = AccountActionToken.objects.select_for_update().select_related("staff_profile", "school").get(pk=record.pk)
        staff = StaffProfile.objects.select_for_update().select_related("campus").get(
            pk=record.staff_profile_id, school_id=record.school_id
        )
        if record.consumed_at or record.expires_at <= timezone.now() or staff.user_id or not staff.is_active:
            return _page("Invitation unavailable", "This invitation is invalid, expired or has already been used.")
        User = get_user_model()
        username = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))
        confirmation = str(request.data.get("confirm_password", ""))
        if len(username) < 3 or len(username) > 150:
            return _page("Choose a valid username", "Your username must contain between 3 and 150 characters.")
        if User.objects.filter(username__iexact=username).exists():
            return _page("Username unavailable", "That username is already in use. Choose another username.")
        if not staff.email.strip() or User.objects.filter(email__iexact=staff.email).exists():
            return _page("Account needs school support", "The recorded work email is unavailable. Ask your school administrator to review this invitation.")
        if password != confirmation:
            return _page("Passwords do not match", "Please go back and enter the same password in both fields.")
        try:
            validate_password(password)
        except ValidationError as exc:
            return _page("Choose a stronger password", " ".join(exc.messages))
        role = record.invited_role
        allowed_roles = {
            SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL,
            SchoolMembership.Role.DEPARTMENT_HEAD, SchoolMembership.Role.TEACHER,
        }
        if role not in allowed_roles:
            return _page("Invitation unavailable", "The assigned role is not valid. Ask your school owner to send a new invitation.")
        if role == SchoolMembership.Role.DEPARTMENT_HEAD and staff.department_record_id is None:
            return _page("Department assignment required", "Ask your school administrator to assign this staff profile to a department and send a new invitation.")
        user = User.objects.create_user(username=username, email=staff.email, password=password, is_active=True)
        SchoolMembership.objects.create(
            user=user, school=record.school, role=role,
            campus=staff.campus if role in {SchoolMembership.Role.TEACHER, SchoolMembership.Role.DEPARTMENT_HEAD} else None,
            department=staff.department_record if role == SchoolMembership.Role.DEPARTMENT_HEAD else None,
        )
        staff.user = user
        staff.save(update_fields=["user", "updated_at"])
        record.consumed_at = timezone.now()
        record.save(update_fields=["consumed_at"])
        AuditEvent.objects.create(
            school=record.school, actor=user, action="staff_account_activated",
            object_type="StaffProfile", object_id=str(staff.pk),
            details={"role": role, "campus_id": str(staff.campus_id) if staff.campus_id else None},
        )
        return _page("Staff account activated", "Your account is active and securely linked to your school's staff profile. You can now sign in to Northstar.", success=True)


class StudentInvitationCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "student_invite"

    @transaction.atomic
    def post(self, request, student_id):
        school_id = request.headers.get("X-School-ID")
        membership = SchoolMembership.objects.filter(
            user=request.user, school_id=school_id, is_active=True,
            school__is_active=True,
            role__in=[SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN],
        ).select_related("school").first()
        if membership is None:
            return Response({"detail": "Only school owners and administrators can invite student accounts."}, status=403)
        student = Student.objects.select_for_update().filter(pk=student_id, school=membership.school).first()
        if student is None:
            return Response({"detail": "Student record not found in this school."}, status=404)
        if not student.email.strip():
            return Response({"detail": "Add the student's verified school email before sending an invitation."}, status=400)
        if student.user_id:
            return Response({"detail": "This student already has a linked account."}, status=409)
        if not _email_ready():
            return Response({"detail": "Student invitations are unavailable until school email delivery is configured."}, status=503)
        raw, _ = _new_action_token(
            AccountActionToken.Purpose.STUDENT_INVITATION,
            student=student, school=membership.school, hours=48,
        )
        invite_url = request.build_absolute_uri(reverse("student-invitation-claim", kwargs={"token": raw}))
        try:
            _send_action_email(
                "Your Northstar student account invitation",
                f"Hello {student.first_name},\n\nYour school has invited you to create a Northstar student account for {membership.school.name}. Use this one-time link within 48 hours:\n{invite_url}\n\nThe link is tied to the email address held by your school.",
                student.email,
            )
        except RuntimeError:
            return Response({"detail": "The student invitation could not be delivered. Check the school's email configuration and try again."}, status=503)
        AuditEvent.objects.create(
            school=membership.school, actor=request.user, action="student_invitation_sent",
            object_type="Student", object_id=str(student.pk),
        )
        return Response({"detail": "A one-time student account invitation has been sent to the student's recorded email address."}, status=202)


class StudentInvitationClaimAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "student_invite"

    def get(self, request, token):
        record = _valid_token(token, AccountActionToken.Purpose.STUDENT_INVITATION)
        if record is None or record.student_id is None:
            return _page("Invitation unavailable", "This invitation is invalid, expired or has already been used.")
        student = record.student
        form = f"""<form method="post"><label for="username">Choose a username</label>
<input id="username" name="username" minlength="3" maxlength="150" required autocomplete="username">
<label for="password">Create a password</label><input id="password" name="password" type="password" required autocomplete="new-password">
<label for="confirm_password">Confirm password</label><input id="confirm_password" name="confirm_password" type="password" required autocomplete="new-password">
<button type="submit">Create my student account</button></form>"""
        return _page(
            "Create your student account",
            f"Welcome {student.first_name}. This invitation is linked to the email address recorded by your school ({student.email}).",
            form=form,
        )

    @transaction.atomic
    def post(self, request, token):
        record = _valid_token(token, AccountActionToken.Purpose.STUDENT_INVITATION)
        if record is None or record.student_id is None or record.school_id is None:
            return _page("Invitation unavailable", "This invitation is invalid, expired or has already been used.")
        record = AccountActionToken.objects.select_for_update().select_related("student", "school").get(pk=record.pk)
        student = Student.objects.select_for_update().get(pk=record.student_id, school_id=record.school_id)
        if record.consumed_at or record.expires_at <= timezone.now() or student.user_id:
            return _page("Invitation unavailable", "This invitation is invalid, expired or has already been used.")
        User = get_user_model()
        username = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))
        confirmation = str(request.data.get("confirm_password", ""))
        if len(username) < 3 or len(username) > 150:
            return _page("Choose a valid username", "Your username must contain between 3 and 150 characters.")
        if User.objects.filter(username__iexact=username).exists():
            return _page("Username unavailable", "That username is already in use. Choose another username.")
        if User.objects.filter(email__iexact=student.email).exists():
            return _page("Account needs school support", "An account already uses this email address. Ask your school administrator to review the account link.")
        if password != confirmation:
            return _page("Passwords do not match", "Please go back and enter the same password in both fields.")
        try:
            validate_password(password)
        except ValidationError as exc:
            return _page("Choose a stronger password", " ".join(exc.messages))
        user = User.objects.create_user(username=username, email=student.email, password=password, is_active=True)
        SchoolMembership.objects.create(user=user, school=record.school, role=SchoolMembership.Role.STUDENT)
        student.user = user
        student.save(update_fields=["user", "updated_at"])
        record.consumed_at = timezone.now()
        record.save(update_fields=["consumed_at"])
        AuditEvent.objects.create(
            school=record.school, actor=user, action="student_account_linked",
            object_type="Student", object_id=str(student.pk),
        )
        return _page("Student account created", "Your account is now securely linked to your school record. You can sign in to Northstar.", success=True)
