from django.contrib import admin

from .models import Employee


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ["__str__", "company", "department", "is_active"]
    list_filter = ["is_active", "company"]
    search_fields = ["first_name", "last_name", "email", "external_id"]
    autocomplete_fields = ["company"]
