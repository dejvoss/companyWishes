import json
from pathlib import Path

import httpx
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.cards.registry import RegistryError, sync_registry


class Command(BaseCommand):
    help = "Import card templates from the cards build (registry.json: file path or https URL)."

    def add_arguments(self, parser):
        parser.add_argument("source", nargs="?", default=str(settings.CARDS_REGISTRY))
        parser.add_argument(
            "--include-drafts",
            action="store_true",
            help="Also import unpublished template versions (local development only).",
        )

    def handle(self, *args, source, include_drafts, **options):
        if include_drafts and not settings.DEBUG:
            raise CommandError("--include-drafts jest dostępne tylko z DEBUG=True.")
        try:
            if source.startswith("https://"):
                response = httpx.get(source, timeout=20)
                response.raise_for_status()
                registry = response.json()
            else:
                registry = json.loads(Path(source).read_text(encoding="utf-8"))
        except (OSError, ValueError, httpx.HTTPError) as exc:
            raise CommandError(f"Nie można wczytać rejestru {source}: {exc}") from exc
        try:
            result = sync_registry(registry, include_drafts=include_drafts)
        except (RegistryError, ValidationError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(f"Szablony: {result['created']} nowych, {result['unchanged']} bez zmian.")
        )
