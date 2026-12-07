"""Regression tests for the hosted deployment configuration contract."""
import os
import subprocess
import sys
import unittest
from pathlib import Path


CHECKER = Path(__file__).with_name("check_deployment.py")
VALID_ENV = {
    "DJANGO_DEBUG": "false",
    "DJANGO_SECRET_KEY": "northstar-test-secret-" + ("x" * 55),
    "DATABASE_URL": "postgresql://app:pass@ep-demo-pooler.us-east-2.aws.neon.tech/northstar?sslmode=require",
    "DATABASE_URL_UNPOOLED": "postgresql://app:pass@ep-demo.us-east-2.aws.neon.tech/northstar?sslmode=require",
    "EMAIL_HOST": "smtp.example.com",
    "EMAIL_HOST_USER": "northstar@example.com",
    "EMAIL_HOST_PASSWORD": "test-only-password",
    "DEFAULT_FROM_EMAIL": "Northstar <northstar@example.com>",
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "EMAIL_USE_TLS": "true",
    "EMAIL_USE_SSL": "false",
    "RENDER_EXTERNAL_HOSTNAME": "northstar-api.example.onrender.com",
}


class DeploymentConfigTests(unittest.TestCase):
    def run_checker(self, **overrides):
        env = os.environ.copy()
        env.update(VALID_ENV)
        env.pop("CACHE_URL", None)
        env.update(overrides)
        return subprocess.run(
            [sys.executable, str(CHECKER)],
            cwd=CHECKER.parent,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_single_worker_can_start_without_redis(self):
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Local-memory cache is enabled", result.stdout)
        self.assertIn("Configure Redis before scaling", result.stdout)

    def test_valid_redis_url_is_accepted(self):
        result = self.run_checker(CACHE_URL="rediss://cache.example.com:6379")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Shared Redis cache is configured", result.stdout)

    def test_invalid_cache_scheme_is_rejected(self):
        result = self.run_checker(CACHE_URL="https://cache.example.com")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CACHE_URL must use redis:// or rediss://", result.stdout)

    def test_render_generated_256_bit_secret_length_is_accepted(self):
        result = self.run_checker(DJANGO_SECRET_KEY="A" * 44)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_secret_shorter_than_render_generated_value_is_rejected(self):
        result = self.run_checker(DJANGO_SECRET_KEY="A" * 43)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY must contain at least 44 characters", result.stdout)


if __name__ == "__main__":
    unittest.main()
