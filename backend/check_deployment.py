"""Fail-fast validation for a real Northstar API deployment.

This checks configuration only. It never prints secret values and does not
claim that an SMTP provider or database is reachable until runtime checks pass.
"""
import os
import sys
from urllib.parse import urlparse

errors = []
warnings = []

def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        errors.append(f"{name} is missing.")
    return value

if os.environ.get("DJANGO_DEBUG", "false").strip().lower() in {"1", "true", "yes"}:
    errors.append("DJANGO_DEBUG must be false in a hosted environment.")

secret = required("DJANGO_SECRET_KEY")
# Render generateValue produces a base64-encoded 256-bit secret (44 characters).
if secret and len(secret) < 44:
    errors.append("DJANGO_SECRET_KEY must contain at least 44 characters.")

runtime_db = required("DATABASE_URL")
migration_db = required("DATABASE_URL_UNPOOLED")
cache_url = os.environ.get("CACHE_URL", "").strip()
if not cache_url:
    warnings.append("CACHE_URL is not configured; the current single-worker deployment uses local-memory cache. Configure Redis before scaling to multiple workers or instances.")
smtp_host = required("EMAIL_HOST")
smtp_user = required("EMAIL_HOST_USER")
smtp_password = required("EMAIL_HOST_PASSWORD")
sender = required("DEFAULT_FROM_EMAIL")
backend = os.environ.get(
    "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend"
).strip()

for name, value in (("DATABASE_URL", runtime_db), ("DATABASE_URL_UNPOOLED", migration_db)):
    if value:
        parsed = urlparse(value)
        if parsed.scheme not in {"postgres", "postgresql", "postgresql+psycopg"} or not parsed.hostname:
            errors.append(f"{name} must be a valid PostgreSQL connection URL.")

if runtime_db and "-pooler" not in (urlparse(runtime_db).hostname or ""):
    warnings.append("DATABASE_URL does not look like a Neon pooled endpoint; confirm your provider's connection guidance.")
if migration_db and "-pooler" in (urlparse(migration_db).hostname or ""):
    errors.append("DATABASE_URL_UNPOOLED must use a direct database endpoint, not a pooler.")

if cache_url and urlparse(cache_url).scheme not in {"redis", "rediss"}:
    errors.append("CACHE_URL must use redis:// or rediss://.")

if backend != "django.core.mail.backends.smtp.EmailBackend":
    errors.append("Hosted email must use Django's SMTP email backend.")
if sender and (".invalid" in sender or "@" not in sender):
    errors.append("DEFAULT_FROM_EMAIL must be a real sender address authorised by your email provider.")

use_tls = os.environ.get("EMAIL_USE_TLS", "true").strip().lower() in {"1", "true", "yes"}
use_ssl = os.environ.get("EMAIL_USE_SSL", "false").strip().lower() in {"1", "true", "yes"}
if use_tls == use_ssl:
    errors.append("Enable exactly one of EMAIL_USE_TLS or EMAIL_USE_SSL.")

if not os.environ.get("RENDER_EXTERNAL_HOSTNAME") and not os.environ.get("DJANGO_ALLOWED_HOSTS"):
    errors.append("Configure the public API hostname through RENDER_EXTERNAL_HOSTNAME or DJANGO_ALLOWED_HOSTS.")

if errors:
    print("Northstar deployment configuration: BLOCKED")
    for item in errors:
        print(f"- {item}")
    for item in warnings:
        print(f"- WARNING: {item}")
    sys.exit(1)

print("Northstar deployment configuration: structurally valid.")
print("Database URLs and SMTP settings are present.")
if cache_url:
    print("Shared Redis cache is configured.")
else:
    print("Local-memory cache is enabled for the current single-worker deployment.")
for item in warnings:
    print(f"WARNING: {item}")
print("Next: verify database connectivity and a real SMTP test message before enabling school registrations.")
if cache_url:
    print("Verify Redis connectivity before enabling school registrations.")
else:
    print("Provision Redis before increasing worker or instance count.")
