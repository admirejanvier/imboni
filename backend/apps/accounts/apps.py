from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Accounts"

    def ready(self):
        from . import admin_site, schema  # noqa: F401  (schema registers the OpenAPI auth extension)

        admin_site.install()
