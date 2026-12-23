from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http.request import split_domain_port

from .models import Company, Domain, Membership
from .validators import validate_subdomain

_CACHE_KEY = "domain:{host}"
_MISS = "__none__"


def normalize_host(raw_host: str) -> str:
    host, _port = split_domain_port(raw_host or "")
    return host.lower().rstrip(".")


def subdomain_host(slug: str) -> str:
    base_host = normalize_host(settings.BASE_DOMAIN)
    return f"{slug}.{base_host}"


def resolve_domain(raw_host: str) -> Domain | None:
    """Host → Domain (with company), cached. Cache stores ids only, never PII."""
    host = normalize_host(raw_host)
    if not host:
        return None
    key = _CACHE_KEY.format(host=host)
    cached = cache.get(key)
    if cached == _MISS:
        return None
    if cached is not None:
        domain = Domain.objects.select_related("company").filter(pk=cached).first()
    else:
        domain = Domain.objects.select_related("company").filter(host=host).first()
        cache.set(key, domain.pk if domain else _MISS, settings.DOMAIN_CACHE_SECONDS)
    if domain is None or not domain.company.is_active:
        return None
    return domain


def invalidate_domain_cache(host: str) -> None:
    cache.delete(_CACHE_KEY.format(host=normalize_host(host)))


def ensure_primary_domain(company: Company) -> Domain:
    domain = company.domains.filter(is_primary=True).first()
    if domain is None:
        host = subdomain_host(company.slug)
        domain = Domain.objects.create(host=host, company=company, is_primary=True)
        invalidate_domain_cache(host)
    return domain


@transaction.atomic
def create_company(*, name: str, slug: str, owner=None, **fields) -> Company:
    validate_subdomain(slug)
    company = Company(name=name, slug=slug, **fields)
    company.full_clean()
    company.save()
    ensure_primary_domain(company)
    if owner is not None:
        Membership.objects.create(user=owner, company=company, role=Membership.Role.OWNER)
    return company


@transaction.atomic
def change_subdomain(company: Company, new_slug: str) -> Domain:
    """Rename the subdomain without breaking sent links.

    The old host stays as a non-primary alias (the Worker answers it with 301),
    so links keep working for their full lifetime.
    """
    validate_subdomain(new_slug)
    company = Company.objects.select_for_update().get(pk=company.pk)
    Domain.objects.filter(company=company, is_primary=True).update(is_primary=False)
    host = subdomain_host(new_slug)
    domain, _ = Domain.objects.update_or_create(host=host, defaults={"company": company, "is_primary": True})
    company.slug = new_slug
    company.save(update_fields=["slug", "updated_at"])
    for d in Domain.objects.filter(company=company):
        transaction.on_commit(lambda h=d.host: invalidate_domain_cache(h))
    return domain


def set_primary_domain(domain: Domain) -> None:
    with transaction.atomic():
        Domain.objects.filter(company=domain.company, is_primary=True).exclude(pk=domain.pk).update(
            is_primary=False
        )
        domain.is_primary = True
        domain.save(update_fields=["is_primary", "updated_at"])
    invalidate_domain_cache(domain.host)


def card_base_url(company: Company) -> str:
    domain = company.primary_domain
    host = domain.host if domain else subdomain_host(company.slug)
    if settings.DEBUG and ":" in settings.BASE_DOMAIN and ":" not in host:
        host = f"{host}:{settings.BASE_DOMAIN.rsplit(':', 1)[1]}"
    return f"{settings.CARD_URL_SCHEME}://{host}"
