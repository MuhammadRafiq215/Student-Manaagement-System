"""Authentication endpoints with conservative anonymous login throttling."""
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.throttling import ScopedRateThrottle


class ThrottledObtainAuthToken(ObtainAuthToken):
    """Limit password-to-token attempts per client IP using DRF's cache."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
