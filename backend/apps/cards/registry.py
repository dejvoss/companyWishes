"""
Card template registry: manifests built by `cards/` (registry.json) → Template/TemplateVersion.

The JSON Schemas live in `cards/schema/` and are the single source of truth for
both the frontend build and this import (see docs/cards-architektura.md).
"""

import json
from functools import cache
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from jsonschema import Draft202012Validator


@cache
def load_schema(name: str) -> dict:
    path = Path(settings.CARDS_SCHEMA_DIR) / name
    return json.loads(path.read_text(encoding="utf-8"))


def _validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(load_schema(name))


def validate_manifest(manifest) -> None:
    errors = sorted(_validator("manifest.schema.json").iter_errors(manifest), key=lambda e: e.path)
    if errors:
        raise ValidationError(
            [f"{'/'.join(map(str, e.path)) or 'manifest'}: {e.message}" for e in errors[:10]]
        )


class RegistryError(Exception):
    pass


@transaction.atomic
def sync_registry(registry: dict, *, include_drafts: bool = False) -> dict[str, int]:
    """Upsert templates from registry.json. Idempotent.

    Only versions frozen in cards/published/ are imported, unless `include_drafts`
    (local development). A published version whose manifest differs from the
    stored one is rejected: cards already sent point at it.
    """
    from .models import Template, TemplateVersion

    manifests = list(registry.get("published", []))
    if include_drafts:
        manifests += registry.get("drafts", [])
    created = unchanged = 0
    for manifest in manifests:
        validate_manifest(manifest)
        template, _ = Template.objects.get_or_create(
            code=manifest["slug"],
            defaults={"name": manifest["name"], "occasion": manifest["occasion"]},
        )
        existing = TemplateVersion.objects.filter(template=template, version=manifest["version"]).first()
        if existing is None:
            TemplateVersion.objects.create(
                template=template, version=manifest["version"], manifest=manifest, is_published=True
            )
            # The catalogue shows the newest version's name/occasion.
            if template.latest_version.version == manifest["version"]:
                Template.objects.filter(pk=template.pk).update(
                    name=manifest["name"], occasion=manifest["occasion"]
                )
            created += 1
        elif existing.manifest != manifest:
            raise RegistryError(
                f"{manifest['slug']}@{manifest['version']}: opublikowana wersja różni się od rejestru — "
                "zmiana wymaga nowej wersji szablonu."
            )
        else:
            unchanged += 1
    return {"created": created, "unchanged": unchanged}
