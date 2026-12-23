from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404


class PanelMixin(LoginRequiredMixin):
    """Every HR panel view: logged in and a member of the active company.

    `get_queryset()` is always scoped with `for_company()` — see `tenant_model`.
    """

    tenant_model = None
    require_edit = False
    require_owner = False

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.membership is None:
            raise PermissionDenied("Brak dostępu do żadnej firmy.")
        if self.require_edit and not request.membership.can_edit:
            raise PermissionDenied("Twoja rola pozwala tylko na podgląd.")
        if self.require_owner and not request.membership.can_manage_company:
            raise PermissionDenied("Tylko właściciel konta może to zrobić.")
        return super().dispatch(request, *args, **kwargs)

    @property
    def company(self):
        return self.request.company

    def get_queryset(self):
        return self.tenant_model.objects.for_company(self.company)

    def get_tenant_object(self, model=None, **lookup):
        return get_object_or_404((model or self.tenant_model).objects.for_company(self.company), **lookup)


class HtmxTemplateMixin:
    """Render only `partial_template_name` for htmx requests (no full page)."""

    partial_template_name = None

    def get_template_names(self):
        if self.request.htmx and self.partial_template_name and not self.request.htmx.boosted:
            return [self.partial_template_name]
        return super().get_template_names()
