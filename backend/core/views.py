from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SchoolMembership, Student
from .permissions import HasSchoolMembershipAndRole
from .serializers import StudentSerializer


class MySchoolsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        memberships = (
            SchoolMembership.objects.filter(
                user=request.user, is_active=True, school__is_active=True
            )
            .select_related("school")
            .order_by("school__name")
        )
        return Response([
            {
                "id": str(item.school_id),
                "name": item.school.name,
                "slug": item.school.slug,
                "role": item.role,
            }
            for item in memberships
        ])


class StudentViewSet(viewsets.ModelViewSet):
    serializer_class = StudentSerializer
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return Student.objects.none()

        queryset = Student.objects.filter(
            school_id=school_id, school__is_active=True
        ).select_related("school", "user")

        membership = SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=school_id,
            school__is_active=True,
            is_active=True,
        ).first()
        if membership is None:
            return Student.objects.none()

        if membership.role == SchoolMembership.Role.STUDENT:
            return queryset.filter(user=self.request.user)
        if membership.role == SchoolMembership.Role.GUARDIAN:
            return queryset.filter(
                guardian_links__guardian=self.request.user,
                guardian_links__school_id=school_id,
                guardian_links__is_active=True,
                guardian_links__student__status=Student.Status.ACTIVE,
            ).distinct()
        return queryset

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed(
            "DELETE",
            detail="Student records cannot be permanently deleted through the API. Archive them by setting status to inactive or withdrawn.",
        )

    def perform_create(self, serializer):
        membership = get_object_or_404(
            SchoolMembership,
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            school__is_active=True,
            is_active=True,
            role__in=[SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN],
        )
        serializer.save(school=membership.school)
