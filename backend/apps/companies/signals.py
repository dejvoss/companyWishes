from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Domain
from .services import invalidate_domain_cache


@receiver([post_save, post_delete], sender=Domain)
def _drop_domain_cache(sender, instance, **kwargs):
    # Cache hygiene only — no business logic lives in signals.
    invalidate_domain_cache(instance.host)
