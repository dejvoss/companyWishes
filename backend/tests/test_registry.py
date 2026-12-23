import pytest
from django.core.exceptions import ValidationError

from apps.cards.contrast import brand_contrast_warnings, contrast_ratio
from apps.cards.models import TemplateVersion
from apps.cards.registry import RegistryError, sync_registry

from .conftest import make_manifest

pytestmark = pytest.mark.django_db


def test_sync_is_idempotent():
    registry = {"published": [make_manifest("birthday-confetti", "birthday")]}
    assert sync_registry(registry) == {"created": 1, "unchanged": 0}
    assert sync_registry(registry) == {"created": 0, "unchanged": 1}
    version = TemplateVersion.objects.get()
    assert version.ref == "birthday-confetti@1" and version.is_published


def test_published_version_cannot_change():
    manifest = make_manifest("birthday-confetti", "birthday")
    sync_registry({"published": [manifest]})
    changed = {**manifest, "name": "Inna nazwa"}
    with pytest.raises(RegistryError):
        sync_registry({"published": [changed]})


def test_invalid_manifest_rejected():
    with pytest.raises(ValidationError):
        sync_registry({"published": [{"slug": "Bad Slug"}]})


def test_contrast():
    assert round(contrast_ratio("#000000", "#ffffff"), 1) == 21.0
    assert contrast_ratio("#777777", "#777777") == 1.0


def test_brand_contrast_warnings(company, template_version):
    company.accent_color = "#fff8f0"  # nearly the template background
    assert len(brand_contrast_warnings(company, template_version)) == 1


def test_drafts_are_imported_only_on_request():
    registry = {"published": [], "drafts": [make_manifest("holiday-snow", "holiday", gift_picker=True)]}
    assert sync_registry(registry) == {"created": 0, "unchanged": 0}
    assert sync_registry(registry, include_drafts=True) == {"created": 1, "unchanged": 0}
