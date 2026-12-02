from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import MySchoolsAPIView, StudentViewSet

router = DefaultRouter()
router.register("students", StudentViewSet, basename="student")

urlpatterns = [
    path("schools/", MySchoolsAPIView.as_view(), name="my-schools"),
    path("", include(router.urls)),
]
