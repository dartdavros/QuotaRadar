"""Functional tests for the two-factor admin login flow.

These cover the guarantees the OTP integration must keep:

* the admin rejects anyone who is not OTP-verified (logged-out or merely
  password-authenticated);
* the two-factor wizard is reachable so an administrator can bootstrap the
  first device after ``createsuperuser``.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from tests._otp import force_login_verified


class TwoFactorLoginFlowTests(TestCase):
    def setUp(self) -> None:
        self.user = get_user_model().objects.create_superuser(
            username="two-factor-root",
            email="two-factor-root@example.test",
            password="test-password",
        )

    def test_anonymous_admin_request_redirects_to_two_factor_login(self) -> None:
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["location"])

    def test_admin_login_redirects_to_two_factor_wizard(self) -> None:
        response = self.client.get(reverse("admin:login"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["location"], "/account/login/?next=/admin/")

    def test_two_factor_login_page_is_reachable(self) -> None:
        response = self.client.get(reverse("two_factor:login"))

        self.assertEqual(response.status_code, 200)

    def test_password_only_session_cannot_reach_admin(self) -> None:
        self.client.force_login(self.user)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["location"])

    def test_verified_session_reaches_admin(self) -> None:
        force_login_verified(self.client, self.user)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)

    def test_setup_view_is_reachable_after_password_login(self) -> None:
        """Bootstrap path: an authenticated (but unverified) admin can enroll a device."""
        self.client.force_login(self.user)

        response = self.client.get(reverse("two_factor:setup"))

        self.assertEqual(response.status_code, 200)


WORKERS = {"celery@web": "pong", "news-default@web": "pong", "news-urgent@web": "pong"}


@patch("apps.monitoring.dashboard.workers.ping_workers", return_value=WORKERS)
class TwoFactorTokenFlowTests(TestCase):
    """The real TOTP wizard must verify the session and grant admin access."""

    def setUp(self) -> None:
        self.user = get_user_model().objects.create_superuser(
            username="two-factor-flow-root",
            email="two-factor-flow-root@example.test",
            password="test-password",
        )

    def password_login(self):
        return self.client.post(
            f"{reverse('two_factor:login')}?next=/admin/",
            {
                "auth-username": self.user.username,
                "auth-password": "test-password",
                "login_view-current_step": "auth",
            },
        )

    def test_totp_setup_confirmation_grants_admin_access(self, _ping) -> None:
        response = self.password_login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["location"], reverse("two_factor:setup"))

        response = self.client.get(reverse("two_factor:setup"))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            reverse("two_factor:setup"),
            {"setup_view-current_step": "welcome"},
        )
        self.assertEqual(response.status_code, 200)
        secret = self.client.session["django_two_factor-qr_secret_key"]
        token = totp(base64.b32decode(secret))

        response = self.client.post(
            reverse("two_factor:setup"),
            {
                "setup_view-current_step": "generator",
                "generator-token": token,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["location"], reverse("two_factor:setup_complete"))

        response = self.client.get(reverse("two_factor:setup_complete"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["location"], "/admin/")

        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        device = TOTPDevice.objects.get(user=self.user)
        self.assertEqual(device.name, "default")
        self.assertTrue(device.confirmed)

    def test_password_login_with_totp_device_requires_token(self, _ping) -> None:
        device = TOTPDevice.objects.create(user=self.user, name="default", confirmed=True)

        response = self.password_login()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="token-otp_token"')
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)

        response = self.client.post(
            f"{reverse('two_factor:login')}?next=/admin/",
            {
                "login_view-current_step": "token",
                "token-otp_token": totp(device.bin_key),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["location"], "/admin/")
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)


class TemporaryOtpDisableTests(TestCase):
    """QUOTARADAR_OTP_ENABLED=false restores password-only admin login."""

    def setUp(self) -> None:
        self.user = get_user_model().objects.create_superuser(
            username="otp-disabled-root",
            email="otp-disabled-root@example.test",
            password="test-password",
        )

    @override_settings(QUOTARADAR_OTP_ENABLED=False)
    def test_admin_login_shows_password_form_without_otp_redirect(self) -> None:
        response = self.client.get(reverse("admin:login"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')

    @override_settings(QUOTARADAR_OTP_ENABLED=False)
    def test_password_login_reaches_admin_when_otp_disabled(self) -> None:
        response = self.client.post(
            reverse("admin:login"),
            {"username": self.user.username, "password": "test-password"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["location"], "/admin/")
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    @override_settings(QUOTARADAR_OTP_ENABLED=False)
    def test_staff_requirement_is_kept_when_otp_disabled(self) -> None:
        user = get_user_model().objects.create_user(
            username="otp-disabled-plain-user",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["location"])


class OtpEnvironmentFlagTests(SimpleTestCase):
    """Only an explicit false disables mandatory OTP."""

    def test_otp_is_enabled_when_flag_is_unset(self) -> None:
        from quotaradar.settings import otp_enabled_from_environment

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("QUOTARADAR_OTP_ENABLED", None)
            self.assertTrue(otp_enabled_from_environment())

    def test_otp_is_disabled_by_explicit_false(self) -> None:
        from quotaradar.settings import otp_enabled_from_environment

        for value in ("false", "FALSE", " false "):
            with self.subTest(value=value), patch.dict(
                os.environ, {"QUOTARADAR_OTP_ENABLED": value}
            ):
                self.assertFalse(otp_enabled_from_environment())

    def test_other_flag_values_keep_otp_enabled(self) -> None:
        from quotaradar.settings import otp_enabled_from_environment

        for value in ("true", "1", "yes", ""):
            with self.subTest(value=value), patch.dict(
                os.environ, {"QUOTARADAR_OTP_ENABLED": value}
            ):
                self.assertTrue(otp_enabled_from_environment())


class TwoFactorLoginTemplateTests(TestCase):
    """The two-factor login page must render with the Django admin design, not
    the package's Bootstrap CDN template."""

    def test_login_page_does_not_load_bootstrap_or_reminder(self) -> None:
        response = self.client.get(reverse("two_factor:login"))

        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        self.assertNotIn("cdnjs.cloudflare.com", body)
        self.assertNotIn("Provide a template named", body)

    def test_login_page_uses_admin_login_stylesheet(self) -> None:
        response = self.client.get(reverse("two_factor:login"))

        self.assertContains(response, "admin/css/login.css")
        self.assertContains(response, "admin/css/base.css")

    def test_login_page_renders_admin_form_markup(self) -> None:
        response = self.client.get(reverse("two_factor:login"))

        self.assertContains(response, 'id="login-form"')
        self.assertContains(response, "form-row")
        self.assertContains(response, "submit-row")

    def test_login_stylesheet_targets_two_factor_fields(self) -> None:
        """The custom stylesheet must cover the real two_factor field types.

        Regression guard: an earlier version used a #content-main selector that
        does not exist in the rendered DOM, so the rules silently did nothing.
        admin/css/login.css only sizes #id_username/#id_password, which
        two_factor does not use (it renders id_auth-username/password), so the
        override must rely on input[type=...] selectors scoped to body.login.
        """
        from django.contrib.staticfiles import finders

        css_path = finders.find("css/two_factor_login.css")
        self.assertTrue(css_path, "css/two_factor_login.css not found by staticfiles")
        css = Path(css_path).read_text(encoding="utf-8")
        self.assertIn(".login", css)
        self.assertIn('input[type="password"]', css)
        self.assertIn("width: 100%", css)
        self.assertNotIn("#content-main", css)
