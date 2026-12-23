from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = (
        "Create a TOTP device for a staff user (the admin requires 2FA). Prints the "
        "otpauth:// URL once — add it to an authenticator app, then keep it secret."
    )

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--reset", action="store_true", help="Replace existing TOTP devices.")

    def handle(self, *args, email, reset, **options):
        user = get_user_model().objects.filter(email__iexact=email).first()
        if user is None or not user.is_staff:
            raise CommandError("Nie ma takiego użytkownika z dostępem do backoffice (is_staff).")
        devices = TOTPDevice.objects.filter(user=user)
        if devices.exists() and not reset:
            raise CommandError("Użytkownik ma już urządzenie 2FA. Użyj --reset, aby je zastąpić.")
        devices.delete()
        device = TOTPDevice.objects.create(user=user, name="authenticator", confirmed=True)
        self.stdout.write("Dodaj do aplikacji uwierzytelniającej (wyświetlane tylko raz):")
        self.stdout.write(device.config_url)
