from django.contrib import admin
from django.urls import include, path

from core.auth import ThrottledObtainAuthToken
from core.views import HealthAPIView, SchoolSignupAPIView

urlpatterns = [
    path("health/", HealthAPIView.as_view(), name="health"),
    path("admin/", admin.site.urls),
    path("api/token/", ThrottledObtainAuthToken.as_view(), name="api-token"),
    path("api/signup/", SchoolSignupAPIView.as_view(), name="api-signup"),
    path("api/", include("core.urls")),
]
