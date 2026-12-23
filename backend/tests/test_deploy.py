"""Production-readiness details that only show up behind Cloudflare."""

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.api.security import visitor_ip
from apps.companies.models import User
from apps.core.utils import get_client_ip


def test_client_ip_from_cloudflare_header(settings):
    settings.CLIENT_IP_HEADER = "HTTP_CF_CONNECTING_IP"
    request = RequestFactory().get("/", REMOTE_ADDR="172.64.0.1", HTTP_CF_CONNECTING_IP="203.0.113.7")
    assert get_client_ip(request) == "203.0.113.7"


def test_client_ip_without_header_uses_remote_addr(settings):
    settings.CLIENT_IP_HEADER = ""
    settings.TRUSTED_PROXY_COUNT = 0
    request = RequestFactory().get("/", REMOTE_ADDR="198.51.100.4", HTTP_X_FORWARDED_FOR="1.2.3.4")
    assert get_client_ip(request) == "198.51.100.4"


def test_visitor_ip_trusts_worker_header_only_after_auth(settings):
    settings.CLIENT_IP_HEADER = ""
    request = RequestFactory().get("/api/r/x", REMOTE_ADDR="10.0.0.1", HTTP_X_CLIENT_IP="203.0.113.9")
    request.auth = True  # Worker secret verified
    assert visitor_ip(request) == "203.0.113.9"
    request.auth = None  # not authenticated: the header is ignored
    assert visitor_ip(request) == "10.0.0.1"


@pytest.mark.django_db
def test_setup_admin_2fa(capsys):
    staff = User.objects.create_user(email="ops@example.test", password="x" * 16, is_staff=True)
    call_command("setup_admin_2fa", "ops@example.test")
    assert "otpauth://totp/" in capsys.readouterr().out
    assert TOTPDevice.objects.filter(user=staff, confirmed=True).count() == 1
    with pytest.raises(CommandError):
        call_command("setup_admin_2fa", "ops@example.test")
    call_command("setup_admin_2fa", "ops@example.test", reset=True)
    assert TOTPDevice.objects.filter(user=staff).count() == 1


@pytest.mark.django_db
def test_setup_admin_2fa_rejects_non_staff():
    User.objects.create_user(email="hr@example.test", password="x" * 16)
    with pytest.raises(CommandError):
        call_command("setup_admin_2fa", "hr@example.test")


@pytest.mark.django_db
def test_admin_hidden_on_public_service(client, settings):
    settings.ADMIN_ENABLED = False
    assert client.get(f"/{settings.ADMIN_URL}").status_code == 404
    assert client.get(f"/{settings.ADMIN_URL}login/").status_code == 404
    assert client.get("/healthz").status_code == 200


@pytest.mark.django_db
def test_admin_available_on_internal_service(client, settings):
    settings.ADMIN_ENABLED = True
    assert client.get(f"/{settings.ADMIN_URL}login/").status_code == 200


@pytest.mark.django_db
def test_admin_2fa_login_in_one_step_with_a_single_device(rf):
    from django_otp.oath import TOTP

    from apps.core.admin_otp import SingleDeviceOTPAdminAuthenticationForm

    staff = User.objects.create_user(email="ops@example.test", password="x" * 16, is_staff=True)
    device = TOTPDevice.objects.create(user=staff, name="authenticator", confirmed=True)
    token = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift).token()

    def form(code):
        data = {"username": "ops@example.test", "password": "x" * 16, "otp_token": str(code).zfill(6)}
        return SingleDeviceOTPAdminAuthenticationForm(rf.post("/"), data=data)

    assert form(token).is_valid()  # one step, no device selection
    assert not form(token).is_valid()  # a code cannot be reused
    assert not form((token + 1) % 1_000_000).is_valid()  # wrong code is rejected

    TOTPDevice.objects.create(user=staff, name="second", confirmed=True)
    ambiguous = form(token)
    assert not ambiguous.is_valid()  # two devices: explicit choice still required
