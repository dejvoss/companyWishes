from django_otp import devices_for_user
from django_otp.admin import OTPAdminAuthenticationForm


class SingleDeviceOTPAdminAuthenticationForm(OTPAdminAuthenticationForm):
    """One-step 2FA login for the backoffice.

    django-otp requires choosing the device explicitly (so a wrong code never
    counts as a failed attempt against unrelated devices, e.g. backup codes),
    which forces a confusing second submit. When the user has exactly one
    confirmed device, choosing it automatically is the same explicit choice.
    """

    def _chosen_device(self, user):
        device = super()._chosen_device(user)
        if device is None:
            devices = list(devices_for_user(user, confirmed=True))
            if len(devices) == 1:
                device = devices[0]
        return device
