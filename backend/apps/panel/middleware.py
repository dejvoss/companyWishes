from apps.companies.models import Membership

SESSION_KEY = "active_company_id"


class ActiveCompanyMiddleware:
    """Attach the user's active membership/company to the request.

    The company id in the session is only a preference; it is always re-checked
    against the user's memberships, so it cannot be used to reach another tenant.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.membership = None
        request.company = None
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            memberships = Membership.objects.filter(user=user, company__is_active=True).select_related(
                "company"
            )
            wanted = request.session.get(SESSION_KEY)
            membership = (wanted and memberships.filter(company_id=wanted).first()) or (
                memberships.order_by("company__name").first()
            )
            if membership:
                request.membership = membership
                request.company = membership.company
        return self.get_response(request)
