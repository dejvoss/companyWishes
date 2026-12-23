"""
Public API consumed by the card frontend through the Cloudflare Worker (same origin).

Contract: cards/schema/card-data.schema.json. Rules (docs/architektura.md, docs/cards-architektura.md):
- tenant comes from the host (`Domain` table); a token never works cross-tenant;
- 404 for a bad token or unknown domain, 410 (branding only) for an expired link;
- opens are counted only by POST from the card's JS, never on GET;
- personal data responses are `Cache-Control: private, no-store`.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI, Status
from ninja.errors import HttpError

from apps.cards import services as cards
from apps.cards.models import Campaign, Recipient, TemplateVersion
from apps.cards.preview import read_preview_token
from apps.gifts import services as gifts

from . import presenters
from .schemas import ErrorOut, SelectionIn, SignatureIn
from .security import IPRateThrottle, WorkerAuth, request_company

api = NinjaAPI(
    title="Życzenia — cards API",
    version="2",
    urls_namespace="public-api",
    auth=WorkerAuth(),
    throttle=[IPRateThrottle("read")],
    docs_url=None,  # Swagger UI loads from a CDN, which our CSP blocks by design
    openapi_url="/openapi.json" if settings.DEBUG else None,
)
WRITE_THROTTLE = [IPRateThrottle("write")]
NOT_FOUND = "Nie znaleziono kartki."
PRIVATE = "private, no-store"


@api.exception_handler(ValidationError)
def _validation_error(request, exc: ValidationError):
    return api.create_response(request, {"detail": " ".join(exc.messages)}, status=422)


def _get_recipient(request, token: str, *, kind: str = "card") -> Recipient:
    recipient = cards.find_recipient(token, request_company(request), kind=kind)
    if recipient is None or not recipient.campaign.is_live:
        raise HttpError(404, NOT_FOUND)
    return recipient


@api.get("/r/{token}", response={200: dict, 404: ErrorOut, 410: dict})
def card(request: HttpRequest, token: str, response: HttpResponse):
    response["Cache-Control"] = PRIVATE
    recipient = _get_recipient(request, token)
    if presenters.is_expired(recipient):
        return Status(410, presenters.expired_out(request, recipient.campaign))
    return presenters.card_out(request, recipient.campaign, recipient)


@api.post("/r/{token}/open", response={204: None, 404: ErrorOut}, throttle=WRITE_THROTTLE)
def register_open(request: HttpRequest, token: str):
    recipient = _get_recipient(request, token)
    if not presenters.is_expired(recipient):
        cards.register_open(recipient)
    return Status(204, None)


@api.get("/r/{token}/sign", response={200: dict, 404: ErrorOut})
def sign_context(request: HttpRequest, token: str, response: HttpResponse):
    """Context for the colleagues' signing page. `token` is the *sign* token."""
    response["Cache-Control"] = PRIVATE
    recipient = _get_recipient(request, token, kind="sign")
    can_sign = not presenters.is_expired(recipient)
    return presenters.sign_context_out(request, recipient, can_sign=can_sign)


@api.post("/r/{token}/sign", response={201: dict, 404: ErrorOut, 422: ErrorOut}, throttle=WRITE_THROTTLE)
def sign(request: HttpRequest, token: str, payload: SignatureIn):
    recipient = _get_recipient(request, token, kind="sign")
    cards.add_signature(recipient, author_name=payload.author_name, message=payload.message)
    return Status(201, {"ok": True})


@api.post("/r/{token}/select", response={200: dict, 404: ErrorOut, 422: ErrorOut}, throttle=WRITE_THROTTLE)
def select(request: HttpRequest, token: str, payload: SelectionIn, response: HttpResponse):
    response["Cache-Control"] = PRIVATE
    recipient = _get_recipient(request, token)
    if presenters.is_expired(recipient) or not recipient.campaign.has_gifts:
        raise HttpError(422, "Wybór prezentu jest niedostępny.")
    address = payload.model_dump(exclude={"product_id"})
    selection = gifts.select_gift(recipient, product_id=payload.product_id, address=address)
    return Status(200, {"ok": True, "option_id": str(selection.product_id), "name": selection.product_name})


@api.get("/preview/{token}", response={200: dict, 404: ErrorOut})
def preview(request: HttpRequest, token: str, response: HttpResponse):
    """HR panel preview (signed, 10-minute token): a campaign's content with a sample
    person, or a catalogue template with sample content."""
    response["Cache-Control"] = PRIVATE
    company = request_company(request)
    claims = read_preview_token(token)
    if not claims or claims.get("co") != company.pk:
        raise HttpError(404, NOT_FOUND)
    if "t" in claims:
        version = (
            TemplateVersion.objects.select_related("template")
            .filter(Q(template__company__isnull=True) | Q(template__company=company), pk=claims["t"])
            .first()
        )
        if version is None:
            raise HttpError(404, NOT_FOUND)
        return presenters.template_preview_out(request, version, company)
    campaign = (
        Campaign.objects.for_company(company)
        .select_related("template_version__template", "company", "price_tier")
        .filter(pk=claims.get("c"))
        .first()
    )
    if campaign is None:
        raise HttpError(404, NOT_FOUND)
    return presenters.card_out(request, campaign, None)
