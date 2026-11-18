"""Phase 5: role management API, audit API, API schema, error handling."""
import pytest

from apps.access.models import RoleAssignment
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db
ASSIGN = "/api/v1/access/assignments/"


def test_district_admin_grants_and_revokes_within_district(roles, geo, officer, make_user, api):
    admin = officer("district_administrator", geo.district_a)
    target = make_user("newleader")
    api.force_authenticate(admin)

    created = api.post(ASSIGN, {"username": "newleader", "role": "village_leader",
                                "unit_code": geo.villages[(2, 1, 1)].code, "reference": "Letter 7/2026"},
                       format="json")
    assert created.status_code == 201, created.json()
    assignment_id = created.json()["id"]

    outside = api.post(ASSIGN, {"username": "newleader", "role": "village_leader",
                                "unit_code": geo.village_b.code, "reference": "x"}, format="json")
    assert outside.status_code == 403

    listed = api.get(ASSIGN, {"username": "newleader"}).json()["results"]
    assert [a["id"] for a in listed] == [assignment_id]

    revoked = api.post(f"{ASSIGN}{assignment_id}/revoke/", {"reason": "Term ended"}, format="json")
    assert revoked.status_code == 200
    assert revoked.json()["is_current"] is False
    assert not RoleAssignment.objects.active().filter(user=target).exists()


def test_district_admin_cannot_see_assignments_elsewhere(roles, geo, officer, api):
    officer("village_leader", geo.village_b)  # in district B
    api.force_authenticate(officer("district_administrator", geo.district_a))
    usernames = {a["user"] for a in api.get(ASSIGN).json()["results"]}
    assert all(a["scope"]["code"].startswith("91") for a in api.get(ASSIGN).json()["results"])
    assert len(usernames) == 1  # only the district admin's own assignment


def test_role_level_mismatch_is_400(roles, geo, officer, make_user, api):
    make_user("x1")
    api.force_authenticate(officer("national_administrator"))
    r = api.post(ASSIGN, {"username": "x1", "role": "village_leader", "unit_code": geo.district_a.code,
                          "reference": "x"}, format="json")
    assert r.status_code == 400


def test_audit_api_only_for_national_auditor(roles, geo, officer, api):
    api.force_authenticate(officer("district_administrator", geo.district_a))
    assert api.get("/api/v1/audit/logs/").status_code == 403
    api.force_authenticate(officer("technical_administrator"))
    assert api.get("/api/v1/audit/logs/").status_code == 403

    AuditLog.objects.create(action="test.event", actor_label="someone")
    api.force_authenticate(officer("auditor"))
    response = api.get("/api/v1/audit/logs/", {"action": "test.event"})
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert api.get("/api/v1/audit/data-access/").status_code == 200


def test_openapi_schema_requires_login_and_generates(api, make_user):
    assert api.get("/api/v1/schema/").status_code == 403
    api.force_authenticate(make_user())
    response = api.get("/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/registry/citizens/" in paths
    assert "/api/v1/access/assignments/" in paths


def test_every_api_endpoint_requires_authentication(api):
    """Security regression test: anonymous clients get 401/403 everywhere except the public endpoints."""
    from django.urls import get_resolver

    public = {"/api/v1/health/", "/api/v1/auth/csrf/", "/api/v1/auth/login/", "/api/v1/auth/mfa/verify/"}
    checked = 0
    for pattern in _api_paths(get_resolver()):
        if pattern in public or "<" in pattern or not pattern.endswith("/"):
            continue  # skip public endpoints, detail routes and slash-less redirect aliases
        response = api.get(pattern)
        assert response.status_code in (401, 403, 405), f"{pattern} -> {response.status_code}"
        checked += 1
    assert checked > 20


def _api_paths(resolver, prefix=""):
    from django.urls import URLPattern, URLResolver

    for entry in resolver.url_patterns:
        route = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            yield from _api_paths(entry, route)
        elif isinstance(entry, URLPattern) and route.startswith("api/v1/"):
            path = "/" + route.replace("^", "").replace("$", "").replace("\\.(?P<format>[a-z0-9]+)/?", "")
            if "(?P" not in path and "\\" not in path:
                yield path
