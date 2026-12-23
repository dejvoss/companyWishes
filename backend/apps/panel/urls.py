from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "panel"

PASSWORD_RESET = {
    "email_template_name": "panel/auth/password_reset_email.txt",
    "subject_template_name": "panel/auth/password_reset_subject.txt",
    "template_name": "panel/auth/password_reset.html",
    "success_url": reverse_lazy("panel:password_reset_done"),
}

urlpatterns = [
    # Auth
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password-reset/", auth_views.PasswordResetView.as_view(**PASSWORD_RESET), name="password_reset"),
    path(
        "password-reset/sent/",
        auth_views.PasswordResetDoneView.as_view(template_name="panel/auth/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="panel/auth/password_reset_confirm.html",
            success_url=reverse_lazy("panel:login"),
        ),
        name="password_reset_confirm",
    ),
    path("switch-company/", views.SwitchCompanyView.as_view(), name="switch_company"),
    # Dashboard
    path("", views.DashboardView.as_view(), name="dashboard"),
    # Employees
    path("employees/", views.EmployeeListView.as_view(), name="employees"),
    path("employees/new/", views.EmployeeCreateView.as_view(), name="employee_create"),
    path("employees/import/", views.EmployeeImportView.as_view(), name="employee_import"),
    path(
        "employees/import/template.csv",
        views.EmployeeImportTemplateView.as_view(),
        name="employee_import_template",
    ),
    path("employees/export.csv", views.EmployeeExportView.as_view(), name="employee_export"),
    path("employees/<int:pk>/", views.EmployeeUpdateView.as_view(), name="employee_edit"),
    path("employees/<int:pk>/delete/", views.EmployeeDeleteView.as_view(), name="employee_delete"),
    # Campaigns
    path("campaigns/", views.CampaignListView.as_view(), name="campaigns"),
    path("campaigns/new/", views.CampaignCreateView.as_view(), name="campaign_create"),
    path("campaigns/preview/", views.CampaignPreviewView.as_view(), name="campaign_preview"),
    path("campaigns/<int:pk>/", views.CampaignDetailView.as_view(), name="campaign"),
    path("campaigns/<int:pk>/edit/", views.CampaignUpdateView.as_view(), name="campaign_edit"),
    path(
        "campaigns/<int:pk>/recipients/add/",
        views.CampaignAddRecipientsView.as_view(),
        name="campaign_add_recipients",
    ),
    path(
        "campaigns/<int:pk>/recipients/<int:recipient_pk>/remove/",
        views.CampaignRemoveRecipientView.as_view(),
        name="campaign_remove_recipient",
    ),
    path(
        "campaigns/<int:pk>/transition/", views.CampaignTransitionView.as_view(), name="campaign_transition"
    ),
    path("campaigns/<int:pk>/links.csv", views.CampaignLinksExportView.as_view(), name="campaign_links"),
    path(
        "campaigns/<int:campaign_pk>/recipients/<int:pk>/signatures/",
        views.RecipientSignaturesView.as_view(),
        name="recipient_signatures",
    ),
    path("signatures/<int:pk>/toggle/", views.SignatureToggleView.as_view(), name="signature_toggle"),
    # Settings
    path("settings/", views.CompanySettingsView.as_view(), name="settings"),
]
