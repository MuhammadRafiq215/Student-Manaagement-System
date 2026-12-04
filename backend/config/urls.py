from django.contrib import admin
from django.urls import include, path

from core.auth import ThrottledObtainAuthToken

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/token/", ThrottledObtainAuthToken.as_view(), name="api-token"),
    path("api/", include("core.urls")),
]
