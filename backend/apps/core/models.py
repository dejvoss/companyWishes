from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("utworzono", auto_now_add=True)
    updated_at = models.DateTimeField("zmieniono", auto_now=True)

    class Meta:
        abstract = True


class TenantQuerySet(models.QuerySet):
    def for_company(self, company):
        """The only sanctioned way to read tenant data outside the admin.

        Deliberately explicit rather than an auto-filtering manager: implicit
        filters are silently bypassed by the admin, `_base_manager` and raw SQL.
        """
        if company is None:
            raise ValueError("for_company() requires a company")
        return self.filter(company=company)


class TenantModel(TimeStampedModel):
    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.CASCADE,
        related_name="+",
        verbose_name="firma",
        db_index=True,
    )

    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True
