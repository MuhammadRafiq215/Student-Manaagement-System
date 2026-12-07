"""Tenant-safe REST workflows for the dedicated institute operations domain."""

from decimal import Decimal, InvalidOperation
from datetime import timedelta
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.models import AuditEvent, School, SchoolMembership
from core.permissions import HasSchoolMembershipAndRole
from . import models as domain


ADMIN_ROLES = {
    SchoolMembership.Role.OWNER,
    SchoolMembership.Role.ADMIN,
    SchoolMembership.Role.PRINCIPAL,
}


def serializer_for(model):
    meta = type("Meta", (), {
        "model": model,
        "fields": "__all__",
        "read_only_fields": (
            "id", "school", "created_at", "updated_at", "created_by", "status",
            "issued_by", "returned_to", "reviewed_by", "reviewed_at",
            "submitted_by", "submitted_at", "approved_by", "approved_at",
            "paid_at", "completed_at", "checked_in_at", "checked_out_at",
            "received_quantity", "net_pay", "subtotal", "anonymised_at",
        ),
    })
    return type(f"{model.__name__}Serializer", (DomainSerializer,), {"Meta": meta})


class DomainSerializer(serializers.ModelSerializer):
    """Validate every school-owned relation against the active tenant."""
    def validate(self, attrs):
        attrs = super().validate(attrs)
        school_id = self.context.get("school_id")
        campus_id = self.context.get("campus_id")
        for field_name, value in attrs.items():
            if isinstance(value, models.Model):
                related_school_id = getattr(value, "school_id", None)
                if related_school_id is not None and str(related_school_id) != str(school_id):
                    raise serializers.ValidationError({
                        field_name: "This record must belong to the active school."
                    })
                related_campus_id = getattr(value, "campus_id", None)
                if campus_id and field_name == "campus" and str(value.pk) != str(campus_id):
                    raise serializers.ValidationError({
                        field_name: "You cannot move records outside your assigned campus."
                    })
                if campus_id and related_campus_id and str(related_campus_id) != str(campus_id):
                    raise serializers.ValidationError({
                        field_name: "This record must belong to the active campus."
                    })

        model = self.Meta.model
        if model is domain.LibraryLoan:
            student = attrs.get("student", getattr(self.instance, "student", None))
            borrower = attrs.get("borrower_name", getattr(self.instance, "borrower_name", ""))
            if not student and not borrower.strip():
                raise serializers.ValidationError("Select a student or enter the borrower's name.")
        if model is domain.LibraryReservation:
            book = attrs.get("book", getattr(self.instance, "book", None))
            student = attrs.get("student", getattr(self.instance, "student", None))
            requested_on = attrs.get("requested_on", getattr(self.instance, "requested_on", timezone.localdate()))
            expires_on = attrs.get("expires_on", getattr(self.instance, "expires_on", None))
            if expires_on and expires_on < requested_on:
                raise serializers.ValidationError({"expires_on": "Expiry date cannot be earlier than the reservation date."})
            active = domain.LibraryReservation.objects.filter(
                school_id=school_id, book=book, student=student,
                status__in=["pending", "ready"],
            )
            if self.instance:
                active = active.exclude(pk=self.instance.pk)
            if book and student and active.exists():
                raise serializers.ValidationError("This student already has an active reservation for the title.")
        if model is domain.TransportRoute:
            vehicle = attrs.get("vehicle", getattr(self.instance, "vehicle", None))
            capacity = attrs.get("capacity_override", getattr(self.instance, "capacity_override", None))
            if vehicle and capacity and capacity > vehicle.capacity:
                raise serializers.ValidationError({"capacity_override": "Route capacity cannot exceed the assigned vehicle capacity."})
        if model is domain.LeaveRequest:
            staff = attrs.get("staff", getattr(self.instance, "staff", None))
            starts = attrs.get("starts_on", getattr(self.instance, "starts_on", None))
            ends = attrs.get("ends_on", getattr(self.instance, "ends_on", None))
            if staff and starts and ends:
                overlaps = domain.LeaveRequest.objects.filter(
                    school_id=school_id, staff=staff,
                    status__in=["pending", "approved"],
                    starts_on__lte=ends, ends_on__gte=starts,
                )
                if self.instance:
                    overlaps = overlaps.exclude(pk=self.instance.pk)
                if overlaps.exists():
                    raise serializers.ValidationError({"starts_on": "This staff member already has a pending or approved leave request for an overlapping period."})
        if model is domain.PayrollRun:
            starts = attrs.get("period_starts_on", getattr(self.instance, "period_starts_on", None))
            ends = attrs.get("period_ends_on", getattr(self.instance, "period_ends_on", None))
            if starts and ends:
                overlaps = domain.PayrollRun.objects.filter(
                    school_id=school_id,
                    period_starts_on__lte=ends, period_ends_on__gte=starts,
                )
                if self.instance:
                    overlaps = overlaps.exclude(pk=self.instance.pk)
                if overlaps.exists():
                    raise serializers.ValidationError({"period_starts_on": "Payroll periods cannot overlap."})
        if model is domain.Payslip:
            base = attrs.get("base_pay", getattr(self.instance, "base_pay", Decimal("0")))
            allowances = attrs.get("allowances", getattr(self.instance, "allowances", Decimal("0")))
            deductions = attrs.get("deductions", getattr(self.instance, "deductions", Decimal("0")))
            run = attrs.get("payroll_run", getattr(self.instance, "payroll_run", None))
            if min(base, allowances, deductions) < 0 or deductions > base + allowances:
                raise serializers.ValidationError("Pay components must be non-negative and deductions cannot exceed gross pay.")
            if run and run.status != "draft":
                raise serializers.ValidationError("Payslips are locked once the payroll run is submitted.")
        if model is domain.InventoryMovement:
            quantity = attrs.get("quantity", getattr(self.instance, "quantity", Decimal("0")))
            unit_cost = attrs.get("unit_cost", getattr(self.instance, "unit_cost", Decimal("0")))
            if quantity <= 0 or unit_cost < 0:
                raise serializers.ValidationError("Stock quantity must be positive and unit cost cannot be negative.")
        if model is domain.PurchaseOrderLine:
            quantity = attrs.get("quantity", getattr(self.instance, "quantity", Decimal("0")))
            price = attrs.get("unit_price", getattr(self.instance, "unit_price", Decimal("0")))
            order = attrs.get("purchase_order", getattr(self.instance, "purchase_order", None))
            if quantity <= 0 or price < 0:
                raise serializers.ValidationError("Order quantity must be positive and unit price cannot be negative.")
            if order and order.status != "draft":
                raise serializers.ValidationError("Purchase order lines are locked after the order is issued.")
        if model is domain.GoodsReceiptLine:
            receipt = attrs.get("receipt", getattr(self.instance, "receipt", None))
            order_line = attrs.get("purchase_order_line", getattr(self.instance, "purchase_order_line", None))
            quantity = attrs.get("quantity_received", getattr(self.instance, "quantity_received", Decimal("0")))
            if receipt and order_line and receipt.purchase_order_id != order_line.purchase_order_id:
                raise serializers.ValidationError("The receipt line must reference a line from its purchase order.")
            if order_line and order_line.received_quantity + quantity > order_line.quantity:
                raise serializers.ValidationError({"quantity_received": "Received quantity cannot exceed the remaining ordered quantity."})
        return attrs


class DomainViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    read_roles = ADMIN_ROLES
    write_roles = ADMIN_ROLES
    queryset = None
    serializer_class = None

    def membership(self):
        return SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            school__is_active=True,
            is_active=True,
        ).first()

    def get_school(self):
        school = School.objects.filter(
            pk=self.request.headers.get("X-School-ID"),
            is_active=True,
            memberships__user=self.request.user,
            memberships__is_active=True,
        ).first()
        if school is None:
            raise ValidationError("Choose an active school membership.")
        return school

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return self.queryset.none()
        queryset = self.queryset.filter(school_id=school_id)
        membership = self.membership()
        if membership and membership.campus_id and any(
            field.name == "campus" for field in queryset.model._meta.fields
        ):
            queryset = queryset.filter(campus_id=membership.campus_id)
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["school_id"] = self.request.headers.get("X-School-ID")
        membership = self.membership()
        context["campus_id"] = membership.campus_id if membership else None
        return context

    def perform_create(self, serializer):
        school = self.get_school()
        values = {"school": school}
        field_names = {field.name for field in serializer.Meta.model._meta.fields}
        if "created_by" in field_names:
            values["created_by"] = self.request.user
        membership = self.membership()
        if "campus" in field_names and membership and membership.campus_id:
            values["campus_id"] = membership.campus_id
        instance = serializer.save(**values)
        self.audit(instance, "created", {"fields": list(serializer.validated_data.keys())})

    def perform_update(self, serializer):
        instance = serializer.save()
        self.audit(instance, "updated", {"fields": list(serializer.validated_data.keys())})

    def audit(self, instance, action_name, details=None):
        AuditEvent.objects.create(
            school=instance.school,
            actor=self.request.user,
            action=f"institute_ops_{action_name}",
            object_type=instance.__class__.__name__,
            object_id=str(instance.pk),
            details=details or {},
        )

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        instance = self.get_object()
        events = AuditEvent.objects.filter(
            school=instance.school,
            object_type=instance.__class__.__name__,
            object_id=str(instance.pk),
        ).select_related("actor").order_by("-created_at")[:100]
        return Response([{
            "id": event.pk,
            "action": event.action,
            "details": event.details,
            "created_at": event.created_at.isoformat(),
            "actor": (
                event.actor.get_full_name() or event.actor.get_username()
                if event.actor else "System"
            ),
        } for event in events])

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if not any(field.name == "status" for field in instance._meta.fields):
            return Response(
                {"detail": "This record is retained for audit history and cannot be deleted."},
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )
        if instance.status in {"archived", "cancelled", "withdrawn"}:
            return Response(status=status.HTTP_204_NO_CONTENT)
        status_field = instance._meta.get_field("status")
        allowed_statuses = {value for value, _label in status_field.choices}
        archived_status = "archived" if "archived" in allowed_statuses or not allowed_statuses else (
            "inactive" if "inactive" in allowed_statuses else
            "cancelled" if "cancelled" in allowed_statuses else None
        )
        if archived_status is None:
            return Response(
                {"detail": "This record is retained for audit history and cannot be archived."},
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )
        instance.status = archived_status
        instance.save(update_fields=["status", "updated_at"])
        self.audit(instance, "archived")
        return Response(status=status.HTTP_204_NO_CONTENT)


def build_viewset(model):
    serializer_class = serializer_for(model)
    return type(
        f"{model.__name__}ViewSet",
        (DomainViewSet,),
        {"queryset": model.objects.all(), "serializer_class": serializer_class},
    )


class LibraryBookViewSet(DomainViewSet):
    queryset = domain.LibraryBook.objects.all()
    serializer_class = serializer_for(domain.LibraryBook)

    @action(detail=False, methods=["post"])
    def create_with_copies(self, request):
        """Create a catalogue title and its physical copies as one transaction."""
        with transaction.atomic():
            book_data = request.data.get("book")
            if not isinstance(book_data, dict):
                raise ValidationError({"book": "Provide the catalogue title details."})
            try:
                copy_count = int(request.data.get("copy_count", 1))
            except (TypeError, ValueError):
                raise ValidationError({"copy_count": "Enter a whole number of copies."})
            if not 1 <= copy_count <= 500:
                raise ValidationError({"copy_count": "Create between 1 and 500 physical copies."})
            barcode_prefix = str(request.data.get("barcode_prefix") or book_data.get("reference") or "").strip()
            if not barcode_prefix:
                raise ValidationError({"barcode_prefix": "A barcode prefix is required."})
            book_serializer = self.get_serializer(data=book_data)
            book_serializer.is_valid(raise_exception=True)
            school = self.get_school()
            membership = self.membership()
            campus_id = membership.campus_id if membership else None
            book = book_serializer.save(
                school=school, campus_id=campus_id, created_by=request.user
            )
            self.audit(book, "created_with_copies", {"copy_count": copy_count})
            copy_serializer_class = serializer_for(domain.LibraryCopy)
            copies = []
            for number in range(1, copy_count + 1):
                copy_serializer = copy_serializer_class(
                    data={"book": str(book.pk), "barcode": f"{barcode_prefix}-{number:03d}"},
                    context=self.get_serializer_context(),
                )
                copy_serializer.is_valid(raise_exception=True)
                try:
                    copy = copy_serializer.save(
                        school=school, campus=book.campus, created_by=request.user
                    )
                except IntegrityError:
                    raise ValidationError({
                        "copies": "A generated barcode already exists. No catalogue or copy records were saved."
                    })
                copies.append(copy)
                self.audit(copy, "created_with_catalogue_title", {"book": str(book.pk)})
            return Response({
                "book": self.get_serializer(book).data,
                "copies": copy_serializer_class(copies, many=True).data,
            }, status=status.HTTP_201_CREATED)


class LibraryCopyViewSet(DomainViewSet):
    queryset = domain.LibraryCopy.objects.select_related("book").all()
    serializer_class = serializer_for(domain.LibraryCopy)

    @action(detail=True, methods=["post"])
    def send_to_repair(self, request, pk=None):
        copy = self.get_object()
        if copy.status != "available":
            raise ValidationError("Only an available copy can be sent for repair.")
        copy.status = "repair"
        copy.save(update_fields=["status", "updated_at"])
        self.audit(copy, "library_copy_sent_to_repair")
        return Response(self.get_serializer(copy).data)

    @action(detail=True, methods=["post"])
    def mark_lost(self, request, pk=None):
        with transaction.atomic():
            copy = self.get_object()
            copy = domain.LibraryCopy.objects.select_for_update().get(pk=copy.pk)
            if copy.status not in {"available", "reserved", "on_loan", "repair"}:
                raise ValidationError("This copy cannot be marked lost from its current state.")
            if copy.status == "reserved":
                reservation = domain.LibraryReservation.objects.select_for_update().filter(
                    copy=copy, status="ready"
                ).first()
                if reservation:
                    reservation.copy = None
                    reservation.status = "pending"
                    reservation.save(update_fields=["copy", "status", "updated_at"])
                    self.audit(reservation, "library_reservation_copy_released")
            if copy.status == "on_loan":
                open_loan = domain.LibraryLoan.objects.select_for_update().filter(
                    copy=copy, status="open"
                ).first()
                if open_loan:
                    open_loan.status = "lost"
                    open_loan.save(update_fields=["status", "updated_at"])
                    self.audit(open_loan, "library_loan_marked_lost")
            copy.status = "lost"
            copy.save(update_fields=["status", "updated_at"])
            self.audit(copy, "library_copy_marked_lost")
        return Response(self.get_serializer(copy).data)

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        copy = self.get_object()
        if copy.status not in {"available", "repair"}:
            raise ValidationError("Only an available or repair-held copy can be physically verified.")
        copy.last_verified_on = timezone.localdate()
        copy.verified_by = request.user
        copy.save(update_fields=["last_verified_on", "verified_by", "updated_at"])
        self.audit(copy, "library_copy_physically_verified", {
            "barcode": copy.barcode, "status": copy.status,
        })
        return Response(self.get_serializer(copy).data)

    @action(detail=True, methods=["post"])
    def restore_available(self, request, pk=None):
        copy = self.get_object()
        if copy.status != "repair":
            raise ValidationError("Only a copy under repair can be restored.")
        copy.status = "available"
        copy.save(update_fields=["status", "updated_at"])
        self.audit(copy, "library_copy_restored")
        return Response(self.get_serializer(copy).data)


class StaffAttendanceViewSet(DomainViewSet):
    queryset = domain.StaffAttendance.objects.select_related("staff").all()
    serializer_class = serializer_for(domain.StaffAttendance)

    @action(detail=True, methods=["post"])
    def clock_out(self, request, pk=None):
        attendance = self.get_object()
        if attendance.attendance_status not in {"present", "late", "remote"} or not attendance.check_in:
            raise ValidationError("Only an attendance entry with a valid check-in can be clocked out.")
        if attendance.check_out:
            raise ValidationError("This attendance entry already has a check-out time.")
        attendance.check_out = timezone.localtime().time().replace(tzinfo=None)
        attendance.save(update_fields=["check_out", "updated_at"])
        self.audit(attendance, "staff_clocked_out")
        return Response(self.get_serializer(attendance).data)


class TransportInspectionViewSet(DomainViewSet):
    queryset = domain.TransportInspection.objects.select_related("vehicle", "inspector").all()
    serializer_class = serializer_for(domain.TransportInspection)

    @action(detail=False, methods=["get"])
    def due_soon(self, request):
        today = timezone.localdate()
        inspections = self.filter_queryset(self.get_queryset()).filter(
            next_due_on__isnull=False, next_due_on__lte=today + timedelta(days=30)
        ).order_by("next_due_on")
        return Response(self.get_serializer(inspections, many=True).data)


class TransportRouteViewSet(DomainViewSet):
    queryset = domain.TransportRoute.objects.select_related("vehicle", "driver").all()
    serializer_class = serializer_for(domain.TransportRoute)

    @action(detail=False, methods=["post"])
    def create_with_stops(self, request):
        """Create a route and its ordered stops as one atomic operation."""
        with transaction.atomic():
            route_data = request.data.get("route")
            stops_data = request.data.get("stops")
            if not isinstance(route_data, dict):
                raise ValidationError({"route": "Provide the route details."})
            if not isinstance(stops_data, list) or not stops_data:
                raise ValidationError({"stops": "Add at least one ordered route stop."})
            route_serializer = self.get_serializer(data=route_data)
            route_serializer.is_valid(raise_exception=True)
            school = self.get_school()
            self.validate_route_driver(route_serializer.validated_data.get("driver"), school)
            membership = self.membership()
            campus_id = membership.campus_id if membership else None
            route = route_serializer.save(
                school=school, campus_id=campus_id, created_by=request.user
            )
            self.audit(route, "created", {"stop_count": len(stops_data)})
            created_stops = []
            for sequence, stop_data in enumerate(stops_data, start=1):
                if not isinstance(stop_data, dict) or not str(stop_data.get("name", "")).strip():
                    raise ValidationError({"stops": "Every stop must have a non-empty name."})
                stop_serializer = serializer_for(domain.TransportStop)(
                    data={
                        "route": str(route.pk),
                        "name": str(stop_data["name"]).strip(),
                        "sequence": sequence,
                    },
                    context=self.get_serializer_context(),
                )
                stop_serializer.is_valid(raise_exception=True)
                stop = stop_serializer.save(
                    school=school, campus=route.campus, created_by=request.user
                )
                created_stops.append(stop)
                self.audit(stop, "route_stop_created", {"route": str(route.pk), "sequence": sequence})
            return Response({
                "route": self.get_serializer(route).data,
                "stops": serializer_for(domain.TransportStop)(created_stops, many=True).data,
            }, status=status.HTTP_201_CREATED)

    def validate_route_driver(self, driver, school):
        if driver is None:
            return
        profile = domain.TransportDriver.objects.filter(
            school=school, staff=driver, status="active"
        ).first()
        if profile is None:
            raise ValidationError({"driver": "Register this employee as an active transport driver before assigning the route."})
        if profile.licence_expires_on and profile.licence_expires_on < timezone.localdate():
            raise ValidationError({"driver": "This driver's licence has expired and cannot be assigned to a route."})

    def perform_create(self, serializer):
        self.validate_route_driver(serializer.validated_data.get("driver"), self.get_school())
        super().perform_create(serializer)

    def perform_update(self, serializer):
        route = self.get_object()
        self.validate_route_driver(
            serializer.validated_data.get("driver", route.driver), route.school
        )
        super().perform_update(serializer)


class FacilityInspectionViewSet(DomainViewSet):
    queryset = domain.FacilityInspection.objects.select_related("space", "inspector").all()
    serializer_class = serializer_for(domain.FacilityInspection)

    @action(detail=False, methods=["get"])
    def due_soon(self, request):
        today = timezone.localdate()
        inspections = self.filter_queryset(self.get_queryset()).filter(
            outcome="pending", scheduled_on__lte=today + timezone.timedelta(days=30)
        ).order_by("scheduled_on")
        return Response(self.get_serializer(inspections, many=True).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        inspection = self.get_object()
        outcome = str(request.data.get("outcome", "")).lower()
        if inspection.outcome != "pending" or outcome not in {"passed", "action_required"}:
            raise ValidationError("Choose passed or action required for a pending inspection.")
        inspection.outcome = outcome
        inspection.completed_on = timezone.localdate()
        inspection.save(update_fields=["outcome", "completed_on", "updated_at"])
        self.audit(inspection, f"facility_inspection_{outcome}")
        return Response(self.get_serializer(inspection).data)


class VisitorProfileViewSet(DomainViewSet):
    queryset = domain.VisitorProfile.objects.all()
    serializer_class = serializer_for(domain.VisitorProfile)

    @action(detail=True, methods=["post"])
    def anonymise(self, request, pk=None):
        visitor = self.get_object()
        if visitor.anonymised_at:
            return Response(self.get_serializer(visitor).data)
        visits = visitor.visits.all()
        if visits.filter(status="checked_in").exists():
            raise ValidationError("A visitor with an active visit cannot be anonymised.")
        if visits.filter(
            models.Q(retention_until__isnull=True) |
            models.Q(retention_until__gt=timezone.localdate())
        ).exists():
            raise ValidationError("Visitor records must reach their configured retention date before anonymisation.")
        visitor.full_name = "Anonymised visitor"
        visitor.phone = ""
        visitor.email = ""
        visitor.organisation = ""
        visitor.anonymised_at = timezone.now()
        visitor.save(update_fields=["full_name", "phone", "email", "organisation", "anonymised_at", "updated_at"])
        self.audit(visitor, "visitor_profile_anonymised", {"visit_count": visits.count()})
        return Response(self.get_serializer(visitor).data)


class LibraryLoanViewSet(DomainViewSet):
    queryset = domain.LibraryLoan.objects.select_related("copy", "student").all()
    serializer_class = serializer_for(domain.LibraryLoan)

    @action(detail=False, methods=["get"])
    def overdue(self, request):
        loans = self.filter_queryset(self.get_queryset()).filter(
            status="open", due_on__lt=timezone.localdate()
        ).order_by("due_on")
        return Response(self.get_serializer(loans, many=True).data)

    def perform_create(self, serializer):
        with transaction.atomic():
            school = self.get_school()
            copy = domain.LibraryCopy.objects.select_for_update().get(
                pk=serializer.validated_data["copy"].pk, school=school
            )
            if copy.status != "available":
                raise ValidationError({"copy": "This physical copy is not available for loan."})
            instance = serializer.save(
                school=school, issued_by=self.request.user,
                status="open", campus=copy.campus, created_by=self.request.user,
            )
            copy.status = "on_loan"
            copy.save(update_fields=["status", "updated_at"])
            self.audit(instance, "issued", {"copy": str(copy.pk)})

    @action(detail=True, methods=["post"])
    def renew(self, request, pk=None):
        with transaction.atomic():
            loan = self.get_object()
            loan = domain.LibraryLoan.objects.select_for_update().select_related("copy").get(pk=loan.pk)
            if loan.status != "open":
                raise ValidationError("Only an open loan can be renewed.")
            if loan.renewal_count >= 2:
                raise ValidationError("This loan has reached the two-renewal limit.")
            if domain.LibraryReservation.objects.filter(
                school=loan.school, book=loan.copy.book, status__in=["pending", "ready"]
            ).filter(
                models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())
            ).exists():
                raise ValidationError("This title has an active reservation and cannot be renewed.")
            loan.due_on = loan.due_on + timedelta(days=14)
            loan.renewal_count += 1
            loan.renewed_at = timezone.now()
            loan.save(update_fields=["due_on", "renewal_count", "renewed_at", "updated_at"])
            self.audit(loan, "renewed", {
                "renewal_count": loan.renewal_count, "new_due_on": loan.due_on.isoformat(),
            })
        return Response(self.get_serializer(loan).data)

    @action(detail=True, methods=["post"], url_path="return")
    def return_copy(self, request, pk=None):
        with transaction.atomic():
            loan = self.get_object()
            loan = domain.LibraryLoan.objects.select_for_update().get(pk=loan.pk)
            if loan.status != "open":
                raise ValidationError("Only an open loan can be returned.")
            copy = domain.LibraryCopy.objects.select_for_update().select_related("book").get(pk=loan.copy_id)
            loan.status = "returned"
            loan.returned_on = timezone.localdate()
            loan.returned_to = request.user
            loan.save(update_fields=["status", "returned_on", "returned_to", "updated_at"])
            reservation = domain.LibraryReservation.objects.select_for_update().filter(
                school=loan.school, book=copy.book, status="pending"
            ).filter(models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())).order_by("created_at", "pk").first()
            if reservation:
                reservation.copy = copy
                reservation.status = "ready"
                reservation.save(update_fields=["copy", "status", "updated_at"])
                copy.status = "reserved"
                self.audit(reservation, "library_reservation_copy_allocated", {"copy": str(copy.pk)})
            else:
                copy.status = "available"
            copy.save(update_fields=["status", "updated_at"])
            self.audit(loan, "returned", {"copy": str(copy.pk)})
        return Response(self.get_serializer(loan).data)


class TransportAllocationViewSet(DomainViewSet):
    queryset = domain.TransportAllocation.objects.select_related("route", "student", "pickup_stop").all()
    serializer_class = serializer_for(domain.TransportAllocation)

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        allocation = self.get_object()
        next_status = str(request.data.get("status", "")).lower()
        allowed = {
            "active": {"suspended", "ended"},
            "suspended": {"active", "ended"},
            "ended": set(),
        }
        if next_status not in allowed.get(allocation.status, set()):
            raise ValidationError("This transport allocation transition is not allowed.")
        allocation.status = next_status
        allocation.save(update_fields=["status", "updated_at"])
        self.audit(allocation, f"transport_allocation_{next_status}")
        return Response(self.get_serializer(allocation).data)

    def perform_create(self, serializer):
        with transaction.atomic():
            school = self.get_school()
            route = domain.TransportRoute.objects.select_for_update().get(
                pk=serializer.validated_data["route"].pk, school=school
            )
            student = serializer.validated_data["student"]
            if domain.TransportAllocation.objects.filter(
                school=school, student=student, status="active"
            ).exists():
                raise ValidationError({"student": "This student already has an active transport allocation."})
            capacity = route.capacity_override or (route.vehicle.capacity if route.vehicle_id else None)
            active_count = domain.TransportAllocation.objects.filter(
                school=school, route=route, status="active"
            ).count()
            if capacity is not None and active_count >= capacity:
                raise ValidationError({"route": "This route has reached its available seat capacity."})
            stop = serializer.validated_data.get("pickup_stop")
            if stop and stop.route_id != route.pk:
                raise ValidationError({"pickup_stop": "Choose a pickup stop on the selected route."})
            instance = serializer.save(school=school, campus=route.campus, status="active", created_by=self.request.user)
            self.audit(instance, "allocated", {"route": str(route.pk), "student": str(student.pk)})


class LeaveRequestViewSet(DomainViewSet):
    queryset = domain.LeaveRequest.objects.select_related("staff", "reviewed_by").all()
    serializer_class = serializer_for(domain.LeaveRequest)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        leave = self.get_object()
        decision = str(request.data.get("decision", "")).lower()
        if decision not in {"approved", "rejected"}:
            raise ValidationError({"decision": "Choose approved or rejected."})
        if leave.status != "pending":
            raise ValidationError("Only pending leave requests can be reviewed.")
        leave.status = decision
        leave.reviewed_by = request.user
        leave.reviewed_at = timezone.now()
        leave.decision_note = str(request.data.get("note", ""))[:500]
        leave.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "updated_at"])
        self.audit(leave, f"leave_{decision}")
        return Response(self.get_serializer(leave).data)


class PayrollRunViewSet(DomainViewSet):
    queryset = domain.PayrollRun.objects.prefetch_related("payslips").all()
    serializer_class = serializer_for(domain.PayrollRun)

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        run = self.get_object()
        action_name = str(request.data.get("action", "")).lower()
        if action_name == "submit" and run.status == "draft":
            run.status = "submitted"
            run.submitted_by = request.user
            run.submitted_at = timezone.now()
        elif action_name == "approve" and run.status == "submitted":
            if run.submitted_by_id == request.user.pk:
                raise ValidationError("A different authorised person must approve a submitted payroll run.")
            if not run.payslips.exists():
                raise ValidationError("Add and validate payslips before approving payroll.")
            run.status = "approved"
            run.approved_by = request.user
            run.approved_at = timezone.now()
        elif action_name == "mark_paid" and run.status == "approved":
            run.status = "paid"
            run.paid_at = timezone.now()
        else:
            raise ValidationError("This payroll transition is not allowed from the current status.")
        run.save()
        self.audit(run, f"payroll_{action_name}")
        return Response(self.get_serializer(run).data)


class MaintenanceWorkOrderViewSet(DomainViewSet):
    queryset = domain.MaintenanceWorkOrder.objects.select_related("space", "assigned_to").all()
    serializer_class = serializer_for(domain.MaintenanceWorkOrder)

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        order = self.get_object()
        next_status = str(request.data.get("status", "")).lower()
        allowed = {
            "open": {"in_progress", "cancelled"},
            "in_progress": {"blocked", "completed", "cancelled"},
            "blocked": {"in_progress", "cancelled"},
            "completed": set(),
            "cancelled": set(),
        }
        if next_status not in allowed.get(order.status, set()):
            raise ValidationError("This work-order transition is not allowed.")
        order.status = next_status
        if next_status == "completed":
            order.completed_at = timezone.now()
        order.save(update_fields=["status", "completed_at", "updated_at"])
        self.audit(order, f"work_order_{next_status}")
        return Response(self.get_serializer(order).data)


class InventoryMovementViewSet(DomainViewSet):
    queryset = domain.InventoryMovement.objects.select_related("item").all()
    serializer_class = serializer_for(domain.InventoryMovement)

    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PUT", detail="Stock ledger entries are immutable. Record a correcting movement instead.")

    def partial_update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PATCH", detail="Stock ledger entries are immutable. Record a correcting movement instead.")

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE", detail="Stock ledger entries are retained for audit history.")

    def perform_create(self, serializer):
        with transaction.atomic():
            school = self.get_school()
            item = domain.InventoryItem.objects.select_for_update().get(
                pk=serializer.validated_data["item"].pk, school=school
            )
            movements = domain.InventoryMovement.objects.filter(item=item)
            balance = Decimal("0")
            for row in movements:
                if row.movement_type == "received":
                    balance += row.quantity
                elif row.movement_type == "issued":
                    balance -= row.quantity
                elif row.adjustment_direction == "increase":
                    balance += row.quantity
                else:
                    balance -= row.quantity
            movement_type = serializer.validated_data["movement_type"]
            quantity = serializer.validated_data["quantity"]
            direction = serializer.validated_data.get("adjustment_direction", "increase")
            if quantity <= 0:
                raise ValidationError({"quantity": "Quantity must be greater than zero."})
            reduces_stock = movement_type == "issued" or (movement_type == "adjustment" and direction == "decrease")
            if reduces_stock and quantity > balance:
                raise ValidationError({"quantity": f"Insufficient stock. Available: {balance}."})
            instance = serializer.save(school=school, campus=item.campus, created_by=self.request.user)
            self.audit(instance, "stock_movement", {
                "item": str(item.pk), "movement_type": movement_type, "quantity": str(quantity),
            })


class PurchaseRequestViewSet(DomainViewSet):
    queryset = domain.PurchaseRequest.objects.select_related("requested_by", "department").all()
    serializer_class = serializer_for(domain.PurchaseRequest)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        purchase_request = self.get_object()
        if purchase_request.status != "draft":
            raise ValidationError("Only draft requests can be submitted.")
        purchase_request.status = "submitted"
        purchase_request.submitted_by = request.user
        purchase_request.submitted_at = timezone.now()
        purchase_request.save(update_fields=["status", "submitted_by", "submitted_at", "updated_at"])
        self.audit(purchase_request, "purchase_request_submitted")
        return Response(self.get_serializer(purchase_request).data)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        purchase_request = self.get_object()
        decision = str(request.data.get("decision", "")).lower()
        if purchase_request.status != "submitted" or decision not in {"approved", "rejected"}:
            raise ValidationError("Only submitted requests can be approved or rejected.")
        if purchase_request.submitted_by_id == request.user.pk:
            raise ValidationError("A different authorised person must review a submitted purchase request.")
        purchase_request.status = decision
        purchase_request.reviewed_by = request.user
        purchase_request.reviewed_at = timezone.now()
        purchase_request.decision_note = str(request.data.get("note", ""))[:500]
        purchase_request.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "updated_at"])
        self.audit(purchase_request, f"purchase_request_{decision}")
        return Response(self.get_serializer(purchase_request).data)


class PurchaseOrderViewSet(DomainViewSet):
    queryset = domain.PurchaseOrder.objects.select_related("supplier", "purchase_request").prefetch_related("lines").all()
    serializer_class = serializer_for(domain.PurchaseOrder)

    @action(detail=False, methods=["post"])
    def create_with_lines(self, request):
        """Create a draft order and its first line as one validated transaction."""
        with transaction.atomic():
            order_data = {
                key: request.data.get(key)
                for key in ("reference", "supplier", "purchase_request", "ordered_on")
                if request.data.get(key) not in (None, "")
            }
            order_serializer = self.get_serializer(data=order_data)
            order_serializer.is_valid(raise_exception=True)
            school = self.get_school()
            membership = self.membership()
            campus_id = membership.campus_id if membership else None
            order = order_serializer.save(
                school=school, campus_id=campus_id, created_by=request.user
            )
            self.audit(order, "created", {"fields": list(order_serializer.validated_data.keys())})
            line_data = request.data.get("line")
            if not isinstance(line_data, dict):
                raise ValidationError({"line": "Provide the first purchase-order line."})
            line_serializer = serializer_for(domain.PurchaseOrderLine)(
                data={**line_data, "purchase_order": str(order.pk)},
                context=self.get_serializer_context(),
            )
            line_serializer.is_valid(raise_exception=True)
            line = line_serializer.save(
                school=school, campus=order.campus, created_by=request.user
            )
            self.audit(line, "purchase_order_line_created", {
                "purchase_order": str(order.pk), "quantity": str(line.quantity),
            })
            return Response({
                "purchase_order": self.get_serializer(order).data,
                "line": serializer_for(domain.PurchaseOrderLine)(line).data,
            }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        order = self.get_object()
        if order.status != "draft" or not order.lines.exists():
            raise ValidationError("A purchase order needs at least one line and must be in draft.")
        if order.purchase_request_id and order.purchase_request.status != "approved":
            raise ValidationError("The linked purchase request must be approved first.")
        order.subtotal = sum(
            (line.quantity * line.unit_price for line in order.lines.all()),
            Decimal("0"),
        )
        order.status = "issued"
        order.issued_at = timezone.now()
        order.save(update_fields=["subtotal", "status", "issued_at", "updated_at"])
        self.audit(order, "purchase_order_issued")
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        """Post a complete goods receipt atomically, including its stock ledger effects."""
        with transaction.atomic():
            order = self.get_object()
            if order.status not in {"issued", "partially_received"}:
                raise ValidationError("Goods can only be received against an issued purchase order.")
            submitted_lines = request.data.get("lines")
            if not isinstance(submitted_lines, list) or not submitted_lines:
                raise ValidationError({"lines": "Add at least one purchase-order line to receive."})
            seen = set()
            locked_lines = []
            for payload in submitted_lines:
                try:
                    line_id = str(payload["purchase_order_line"])
                except (KeyError, TypeError):
                    raise ValidationError({"lines": "Every receipt line must identify a purchase-order line."})
                if line_id in seen:
                    raise ValidationError({"lines": "A purchase-order line may appear only once in a receipt."})
                seen.add(line_id)
                try:
                    line = domain.PurchaseOrderLine.objects.select_for_update().get(
                        pk=line_id, school=order.school, purchase_order=order
                    )
                except (domain.PurchaseOrderLine.DoesNotExist, ValueError):
                    raise ValidationError({"lines": "A receipt line must belong to this purchase order."})
                try:
                    quantity = Decimal(str(payload.get("quantity_received", "")))
                except (InvalidOperation, TypeError, ValueError):
                    raise ValidationError({"lines": "Received quantities must be valid decimal numbers."})
                if quantity <= 0 or line.received_quantity + quantity > line.quantity:
                    raise ValidationError({"lines": f"Received quantity for {line.description} must be positive and cannot exceed the outstanding order quantity."})
                locked_lines.append((line, quantity))

            receipt = domain.GoodsReceipt.objects.create(
                school=order.school,
                campus=order.campus,
                created_by=request.user,
                purchase_order=order,
                reference=str(request.data.get("reference", "")).strip()[:60],
                received_on=request.data.get("received_on") or timezone.localdate(),
                delivery_note=str(request.data.get("delivery_note", "")).strip()[:100],
                notes=str(request.data.get("notes", "")).strip(),
            )
            for line, quantity in locked_lines:
                receipt_line = domain.GoodsReceiptLine.objects.create(
                    school=order.school,
                    campus=order.campus,
                    created_by=request.user,
                    receipt=receipt,
                    purchase_order_line=line,
                    quantity_received=quantity,
                )
                line.received_quantity += quantity
                line.save(update_fields=["received_quantity", "updated_at"])
                self.audit(receipt_line, "goods_receipt_line_posted", {
                    "purchase_order_line": str(line.pk), "quantity": str(quantity),
                })
                if line.item_id:
                    movement = domain.InventoryMovement.objects.create(
                        school=order.school,
                        campus=line.item.campus,
                        created_by=request.user,
                        item=line.item,
                        movement_type="received",
                        quantity=quantity,
                        unit_cost=line.unit_price,
                        reference=receipt.reference,
                        notes=f"Goods receipt {receipt.reference}",
                    )
                    self.audit(movement, "stock_movement", {
                        "item": str(line.item_id), "movement_type": "received",
                        "quantity": str(quantity), "receipt": str(receipt.pk),
                    })
            all_lines = list(domain.PurchaseOrderLine.objects.filter(purchase_order=order).only("quantity", "received_quantity"))
            order.status = "received" if all(row.received_quantity >= row.quantity for row in all_lines) else "partially_received"
            order.save(update_fields=["status", "updated_at"])
            self.audit(receipt, "goods_receipt_posted", {
                "purchase_order": str(order.pk), "line_count": len(locked_lines),
            })
            self.audit(order, f"purchase_order_{order.status}")
            return Response({
                "receipt": serializer_for(domain.GoodsReceipt)(receipt).data,
                "purchase_order": self.get_serializer(order).data,
            }, status=status.HTTP_201_CREATED)


class GoodsReceiptViewSet(DomainViewSet):
    queryset = domain.GoodsReceipt.objects.select_related("purchase_order").all()
    serializer_class = serializer_for(domain.GoodsReceipt)

    def perform_create(self, serializer):
        with transaction.atomic():
            school = self.get_school()
            order = domain.PurchaseOrder.objects.select_for_update().get(
                pk=serializer.validated_data["purchase_order"].pk, school=school
            )
            if order.status not in {"issued", "partially_received"}:
                raise ValidationError("Goods can only be received against an issued purchase order.")
            receipt = serializer.save(school=school, campus=order.campus, created_by=self.request.user)
            self.audit(receipt, "goods_receipt_opened", {"purchase_order": str(order.pk)})


class GoodsReceiptLineViewSet(DomainViewSet):
    queryset = domain.GoodsReceiptLine.objects.select_related(
        "receipt__purchase_order", "purchase_order_line__item"
    ).all()
    serializer_class = serializer_for(domain.GoodsReceiptLine)

    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PUT", detail="Goods receipt lines are immutable after posting.")

    def partial_update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PATCH", detail="Goods receipt lines are immutable after posting.")

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE", detail="Goods receipt lines are retained for stock reconciliation.")

    def perform_create(self, serializer):
        with transaction.atomic():
            school = self.get_school()
            receipt = serializer.validated_data["receipt"]
            line = domain.PurchaseOrderLine.objects.select_for_update().get(
                pk=serializer.validated_data["purchase_order_line"].pk,
                school=school,
            )
            if receipt.purchase_order_id != line.purchase_order_id:
                raise ValidationError("The receipt and purchase-order line must belong to the same order.")
            if receipt.purchase_order.status not in {"issued", "partially_received"}:
                raise ValidationError("Only an issued purchase order can receive goods.")
            quantity = serializer.validated_data["quantity_received"]
            if quantity <= 0 or line.received_quantity + quantity > line.quantity:
                raise ValidationError("Received quantity must be positive and cannot exceed the remaining ordered quantity.")
            instance = serializer.save(school=school, campus=receipt.campus, created_by=self.request.user)
            line.received_quantity += quantity
            line.save(update_fields=["received_quantity", "updated_at"])
            if line.item_id:
                domain.InventoryMovement.objects.create(
                    school=school, campus=line.item.campus, item=line.item,
                    movement_type="received", quantity=quantity,
                    unit_cost=line.unit_price, reference=receipt.reference,
                    notes=f"Goods receipt {receipt.reference}",
                    created_by=self.request.user,
                )
            order = receipt.purchase_order
            all_lines = list(order.lines.all())
            order.status = "received" if all(row.received_quantity >= row.quantity for row in all_lines) else "partially_received"
            order.save(update_fields=["status", "updated_at"])
            self.audit(instance, "goods_received", {"quantity": str(quantity), "purchase_order": str(order.pk)})


class VisitorVisitViewSet(DomainViewSet):
    queryset = domain.VisitorVisit.objects.select_related("visitor", "host").all()
    serializer_class = serializer_for(domain.VisitorVisit)

    @action(detail=True, methods=["post"])
    def check_in(self, request, pk=None):
        visit = self.get_object()
        if visit.status != "scheduled":
            raise ValidationError("Only scheduled visits can check in.")
        if domain.VisitorVisit.objects.filter(
            school=visit.school, visitor=visit.visitor, status="checked_in"
        ).exclude(pk=visit.pk).exists():
            raise ValidationError("This visitor already has an active visit.")
        visit.status = "checked_in"
        visit.checked_in_at = timezone.now()
        visit.save(update_fields=["status", "checked_in_at", "updated_at"])
        self.audit(visit, "visitor_checked_in")
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def check_out(self, request, pk=None):
        visit = self.get_object()
        if visit.status != "checked_in":
            raise ValidationError("Only checked-in visits can check out.")
        visit.status = "checked_out"
        visit.checked_out_at = timezone.now()
        visit.save(update_fields=["status", "checked_out_at", "updated_at"])
        self.audit(visit, "visitor_checked_out")
        return Response(self.get_serializer(visit).data)


class LibraryReservationViewSet(DomainViewSet):
    queryset = domain.LibraryReservation.objects.select_related("book", "student", "copy").all()
    serializer_class = serializer_for(domain.LibraryReservation)

    @action(detail=False, methods=["get"])
    def queue(self, request):
        reservations = self.filter_queryset(self.get_queryset()).filter(
            status__in=["pending", "ready"]
        ).order_by("created_at", "pk")
        return Response(self.get_serializer(reservations, many=True).data)

    @action(detail=True, methods=["post"])
    def fulfil(self, request, pk=None):
        with transaction.atomic():
            reservation = self.get_object()
            reservation = domain.LibraryReservation.objects.select_for_update().get(pk=reservation.pk)
            if reservation.status != "pending":
                raise ValidationError("Only pending reservations can be allocated.")
            if reservation.expires_on and reservation.expires_on < timezone.localdate():
                reservation.status = "expired"
                reservation.save(update_fields=["status", "updated_at"])
                self.audit(reservation, "library_reservation_expired")
                return Response(self.get_serializer(reservation).data)
            # Serialise allocations for this title so staff cannot skip an older request.
            domain.LibraryBook.objects.select_for_update().get(pk=reservation.book_id)
            first_in_queue = domain.LibraryReservation.objects.filter(
                school=reservation.school, book_id=reservation.book_id, status="pending"
            ).filter(models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())).order_by("created_at", "pk").first()
            if first_in_queue and first_in_queue.pk != reservation.pk:
                raise ValidationError("Allocate the oldest pending reservation for this title first.")
            copy = domain.LibraryCopy.objects.select_for_update().filter(
                school=reservation.school, book_id=reservation.book_id, status="available"
            ).order_by("barcode").first()
            if copy is None:
                raise ValidationError("No available physical copy can be allocated to this reservation yet.")
            reservation.copy = copy
            reservation.status = "ready"
            reservation.save(update_fields=["copy", "status", "updated_at"])
            copy.status = "reserved"
            copy.save(update_fields=["status", "updated_at"])
            self.audit(reservation, "library_reservation_copy_allocated", {"copy": str(copy.pk)})
            self.audit(copy, "library_copy_reserved", {"reservation": str(reservation.pk)})
        return Response(self.get_serializer(reservation).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            reservation = self.get_object()
            reservation = domain.LibraryReservation.objects.select_for_update().get(pk=reservation.pk)
            if reservation.status not in {"pending", "ready"}:
                raise ValidationError("Only a pending or ready reservation can be cancelled.")
            domain.LibraryBook.objects.select_for_update().get(pk=reservation.book_id)
            copy = None
            if reservation.copy_id:
                copy = domain.LibraryCopy.objects.select_for_update().get(pk=reservation.copy_id)
            reservation.status = "cancelled"
            reservation.copy = None
            reservation.save(update_fields=["status", "copy", "updated_at"])
            if copy:
                next_reservation = domain.LibraryReservation.objects.select_for_update().filter(
                    school=reservation.school, book_id=reservation.book_id, status="pending"
                ).filter(models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())).order_by("created_at", "pk").first()
                if next_reservation:
                    next_reservation.copy = copy
                    next_reservation.status = "ready"
                    next_reservation.save(update_fields=["copy", "status", "updated_at"])
                    copy.status = "reserved"
                    self.audit(next_reservation, "library_reservation_copy_allocated", {"copy": str(copy.pk)})
                else:
                    copy.status = "available"
                copy.save(update_fields=["status", "updated_at"])
            self.audit(reservation, "library_reservation_cancelled")
        return Response(self.get_serializer(reservation).data)

    @action(detail=True, methods=["post"])
    def expire(self, request, pk=None):
        with transaction.atomic():
            reservation = self.get_object()
            reservation = domain.LibraryReservation.objects.select_for_update().get(pk=reservation.pk)
            if reservation.status not in {"pending", "ready"}:
                raise ValidationError("Only a pending or ready reservation can expire.")
            if reservation.expires_on is None or reservation.expires_on >= timezone.localdate():
                raise ValidationError("This reservation has not reached its expiry date.")
            domain.LibraryBook.objects.select_for_update().get(pk=reservation.book_id)
            copy = None
            if reservation.copy_id:
                copy = domain.LibraryCopy.objects.select_for_update().get(pk=reservation.copy_id)
            reservation.status = "expired"
            reservation.copy = None
            reservation.save(update_fields=["status", "copy", "updated_at"])
            if copy:
                next_reservation = domain.LibraryReservation.objects.select_for_update().filter(
                    school=reservation.school, book_id=reservation.book_id, status="pending"
                ).filter(models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())).order_by("created_at", "pk").first()
                if next_reservation:
                    next_reservation.copy = copy
                    next_reservation.status = "ready"
                    next_reservation.save(update_fields=["copy", "status", "updated_at"])
                    copy.status = "reserved"
                    self.audit(next_reservation, "library_reservation_copy_allocated", {"copy": str(copy.pk)})
                else:
                    copy.status = "available"
                copy.save(update_fields=["status", "updated_at"])
            self.audit(reservation, "library_reservation_expired")
        return Response(self.get_serializer(reservation).data)

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        with transaction.atomic():
            reservation = self.get_object()
            reservation = domain.LibraryReservation.objects.select_for_update().select_related("student", "copy").get(pk=reservation.pk)
            if reservation.status != "ready" or reservation.copy_id is None:
                raise ValidationError("Only a reservation with an allocated copy can be issued.")
            copy = domain.LibraryCopy.objects.select_for_update().get(pk=reservation.copy_id)
            if copy.status != "reserved":
                raise ValidationError("The allocated physical copy is no longer reserved.")
            issued_on = timezone.localdate()
            loan = domain.LibraryLoan.objects.create(
                school=reservation.school,
                campus=copy.campus,
                created_by=request.user,
                issued_by=request.user,
                copy=copy,
                student=reservation.student,
                issued_on=issued_on,
                due_on=issued_on + timedelta(days=14),
                status="open",
            )
            copy.status = "on_loan"
            copy.save(update_fields=["status", "updated_at"])
            reservation.status = "fulfilled"
            reservation.save(update_fields=["status", "updated_at"])
            self.audit(loan, "issued_from_reservation", {"reservation": str(reservation.pk), "copy": str(copy.pk)})
            self.audit(reservation, "library_reservation_fulfilled", {"loan": str(loan.pk)})
        return Response({
            "reservation": self.get_serializer(reservation).data,
            "loan": serializer_for(domain.LibraryLoan)(loan).data,
        })


class PayrollPayslipViewSet(DomainViewSet):
    queryset = domain.Payslip.objects.select_related("payroll_run", "staff").all()
    serializer_class = serializer_for(domain.Payslip)

    def perform_create(self, serializer):
        data = serializer.validated_data
        base = data["base_pay"]
        allowances = data.get("allowances", Decimal("0"))
        deductions = data.get("deductions", Decimal("0"))
        if min(base, allowances, deductions) < 0 or deductions > base + allowances:
            raise ValidationError("Pay components must be non-negative and deductions cannot exceed gross pay.")
        calculated = base + allowances - deductions
        supplied = data.get("net_pay", calculated)
        if supplied != calculated:
            raise ValidationError({"net_pay": "Net pay must equal base pay plus allowances minus deductions."})
        run = data["payroll_run"]
        if run.status != "draft":
            raise ValidationError("Payslips can only be added while the payroll run is in draft.")
        serializer.save(school=self.get_school(), campus=run.campus, created_by=self.request.user, net_pay=calculated)
        self.audit(serializer.instance, "payslip_created", {"net_pay": str(calculated)})


def register_domain_routes(router):
    registry = [
        ("library-books", domain.LibraryBook, "library-book", LibraryBookViewSet),
        ("library-copies", domain.LibraryCopy, "library-copy", LibraryCopyViewSet),
        ("library-loans", domain.LibraryLoan, "library-loan", LibraryLoanViewSet),
        ("library-reservations", domain.LibraryReservation, "library-reservation", LibraryReservationViewSet),
        ("transport-vehicles", domain.TransportVehicle, "transport-vehicle", None),
        ("transport-drivers", domain.TransportDriver, "transport-driver", None),
        ("transport-routes", domain.TransportRoute, "transport-route", TransportRouteViewSet),
        ("transport-stops", domain.TransportStop, "transport-stop", None),
        ("transport-allocations", domain.TransportAllocation, "transport-allocation", TransportAllocationViewSet),
        ("transport-inspections", domain.TransportInspection, "transport-inspection", TransportInspectionViewSet),
        ("staff-attendance", domain.StaffAttendance, "staff-attendance", StaffAttendanceViewSet),
        ("leave-requests", domain.LeaveRequest, "leave-request", LeaveRequestViewSet),
        ("payroll-runs", domain.PayrollRun, "payroll-run", PayrollRunViewSet),
        ("payslips", domain.Payslip, "payslip", PayrollPayslipViewSet),
        ("facility-buildings", domain.FacilityBuilding, "facility-building", None),
        ("facility-spaces", domain.FacilitySpace, "facility-space", None),
        ("facility-assets", domain.FacilityAsset, "facility-asset", None),
        ("maintenance-work-orders", domain.MaintenanceWorkOrder, "maintenance-work-order", MaintenanceWorkOrderViewSet),
        ("facility-inspections", domain.FacilityInspection, "facility-inspection", FacilityInspectionViewSet),
        ("inventory-items", domain.InventoryItem, "inventory-item", None),
        ("inventory-movements", domain.InventoryMovement, "inventory-movement", InventoryMovementViewSet),
        ("suppliers", domain.Supplier, "supplier", None),
        ("purchase-requests", domain.PurchaseRequest, "purchase-request", PurchaseRequestViewSet),
        ("purchase-orders", domain.PurchaseOrder, "purchase-order", PurchaseOrderViewSet),
        ("purchase-order-lines", domain.PurchaseOrderLine, "purchase-order-line", None),
        ("goods-receipts", domain.GoodsReceipt, "goods-receipt", GoodsReceiptViewSet),
        ("goods-receipt-lines", domain.GoodsReceiptLine, "goods-receipt-line", GoodsReceiptLineViewSet),
        ("visitor-profiles", domain.VisitorProfile, "visitor-profile", VisitorProfileViewSet),
        ("visitor-visits", domain.VisitorVisit, "visitor-visit", VisitorVisitViewSet),
    ]
    for path, model, basename, viewset in registry:
        router.register(path, viewset or build_viewset(model), basename=basename)
