from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"

    def ready(self):
        from django.conf import settings
        from django.contrib import admin

        if settings.ADMIN_REQUIRE_2FA:
            from django_otp.admin import OTPAdminSite

            from .admin_otp import SingleDeviceOTPAdminAuthenticationForm

            # Documented django-otp pattern: keeps all existing registrations.
            admin.site.__class__ = OTPAdminSite
            admin.site.login_form = SingleDeviceOTPAdminAuthenticationForm
        admin.site.site_header = "Życzenia — backoffice"
        admin.site.site_title = "Życzenia"
