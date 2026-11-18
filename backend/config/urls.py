from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

api_v1 = [
    path("", include("apps.core.urls")),
    path("auth/", include("apps.accounts.urls")),
    path("access/", include("apps.access.urls")),
    path("audit/", include("apps.audit.urls")),
    path("geography/", include("apps.geography.urls")),
    path("registry/", include("apps.registry.urls")),
    path("services/", include("apps.services.urls")),
    path("cases/", include("apps.cases.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("integrations/", include("apps.integrations.urls")),
    path("health/", include("apps.health.urls")),
    path("education/", include("apps.education.urls")),
    path("social/", include("apps.social.urls")),
    path("payments/", include("apps.payments.urls")),
    path("infrastructure/", include("apps.infrastructure.urls")),
    path("community/", include("apps.community.urls")),
    path("portal/", include("apps.portal.urls")),
    path("reports/", include("apps.reports.urls")),
    # API documentation (signed-in users only)
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api-docs"),
]

urlpatterns = [
    # The console's own login has no second factor: send people to the Imboni login.
    path("admin/login/", RedirectView.as_view(url=f"{settings.FRONTEND_URL}login?next=/admin/",
                                              permanent=False)),
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
]

if settings.FRONTEND_URL != "/":  # e.g. local dev: Django on :8000, Next.js on :3000
    urlpatterns.insert(0, path("", RedirectView.as_view(url=settings.FRONTEND_URL, permanent=False)))
