from rest_framework.routers import DefaultRouter

from .api import register_domain_routes

router = DefaultRouter()
register_domain_routes(router)

urlpatterns = router.urls
