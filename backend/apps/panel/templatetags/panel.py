from django import template

register = template.Library()

STATUS_TONES = {
    "draft": "neutral",
    "awaiting_payment": "warning",
    "paid": "info",
    "sending": "success",
    "selection_open": "success",
    "selection_closed": "info",
    "fulfilling": "info",
    "delivered": "success",
    "archived": "neutral",
}


@register.inclusion_tag("panel/components/status_badge.html")
def status_badge(campaign):
    return {"label": campaign.get_status_display(), "tone": STATUS_TONES.get(campaign.status, "neutral")}


@register.simple_tag(takes_context=True)
def nav_active(context, *url_names):
    match = context["request"].resolver_match
    current = f"{match.namespace}:{match.url_name}" if match else ""
    return "is-active" if current in url_names else ""


@register.simple_tag(takes_context=True)
def query_transform(context, **kwargs):
    """Keep current GET params (search, filters) while changing e.g. the page."""
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    return params.urlencode()


@register.filter
def percent(part, whole):
    return round(100 * part / whole) if whole else 0
