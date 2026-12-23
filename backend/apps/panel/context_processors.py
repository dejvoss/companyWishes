from apps.companies.models import Membership


def panel(request):
    membership = getattr(request, "membership", None)
    if membership is None:
        return {}
    return {
        "membership": membership,
        "company": membership.company,
        "all_memberships": Membership.objects.filter(
            user=request.user, company__is_active=True
        ).select_related("company"),
    }
