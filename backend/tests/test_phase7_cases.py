"""Phase 7: complaints & case management, announcements."""
import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from apps.cases import services
from apps.cases.models import CaseEvent
from apps.notifications.models import Notification
from apps.notifications.services import publish_announcement

from .conftest import PURPOSE

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx(roles, geo, officer, make_citizen):
    village = geo.villages[(1, 1, 1)]
    return dict(
        geo=geo, village=village, reporter=make_citizen(village),
        leader=officer("village_leader", village),
        cell=officer("cell_executive", geo.cells[(1, 1)]),
        sector=officer("sector_executive", geo.sectors[1]),
        other_leader=officer("village_leader", geo.village_b),
    )


def open_case(ctx, **kw):
    case, _ = services.open_case(actor=ctx["leader"], village=ctx["village"], case_type=kw.pop("case_type", "complaint"),
                                 title="Broken water point", description="Synthetic report", reporter=ctx["reporter"],
                                 **kw)
    return case


def test_escalation_moves_authority_upward(ctx):
    case = open_case(ctx)
    services.add_note(actor=ctx["leader"], case=case, body="Visited site")
    services.escalate(actor=ctx["leader"], case=case, reason="Needs cell budget")
    assert case.current_level == "cell"
    with pytest.raises(PermissionDenied):  # leader can no longer act
        services.resolve(actor=ctx["leader"], case=case, resolution="fixed")
    services.assign(actor=ctx["cell"], case=case, assignee=ctx["cell"])
    services.resolve(actor=ctx["cell"], case=case, resolution="Pipe replaced")
    services.close(actor=ctx["cell"], case=case)
    kinds = list(case.events.values_list("kind", flat=True))
    assert kinds == ["created", "note", "escalated", "assigned", "status", "status"]


def test_wider_level_can_take_over(ctx):
    case = open_case(ctx)
    services.resolve(actor=ctx["sector"], case=case, resolution="Handled by sector")
    assert case.status == "resolved"


def test_officer_elsewhere_cannot_act_or_open(ctx):
    case = open_case(ctx)
    with pytest.raises(PermissionDenied):
        services.add_note(actor=ctx["other_leader"], case=case, body="x")
    with pytest.raises(PermissionDenied):
        services.open_case(actor=ctx["other_leader"], village=ctx["village"], case_type="incident", title="x",
                           description="y")


def test_escalation_and_resolution_need_reasons(ctx):
    case = open_case(ctx)
    with pytest.raises(ValidationError):
        services.escalate(actor=ctx["leader"], case=case, reason=" ")
    with pytest.raises(ValidationError):
        services.resolve(actor=ctx["leader"], case=case, resolution="")


def test_social_protection_cases_are_sensitive(ctx, api):
    case, _ = services.open_case(actor=ctx["cell"], village=ctx["village"], case_type="social_protection",
                                 title="Support needed", description="synthetic", start_level="cell")
    assert case.is_sensitive
    api.force_authenticate(ctx["leader"])
    assert api.get("/api/v1/cases/", **PURPOSE).json()["count"] == 0
    api.force_authenticate(ctx["cell"])
    assert api.get("/api/v1/cases/", **PURPOSE).json()["count"] == 1


def test_internal_notes_not_sent_to_reporter_public_notes_are(ctx):
    case = open_case(ctx)
    services.add_note(actor=ctx["leader"], case=case, body="internal detail")
    public = services.add_note(actor=ctx["leader"], case=case, body="Technician visits Monday", is_internal=False)
    assert public.is_internal is False
    reporter_events = case.events.filter(visible_to_reporter=True, kind=CaseEvent.Kind.NOTE)
    assert [e.comment for e in reporter_events] == ["Technician visits Monday"]


def test_case_api_flow(ctx, api):
    api.force_authenticate(ctx["leader"])
    created = api.post("/api/v1/cases/", {"village_code": ctx["village"].code, "case_type": "incident",
                                          "title": "Fallen tree", "description": "Blocking path"}, format="json")
    assert created.status_code == 201, created.json()
    cid = created.json()["id"]
    assert api.post(f"/api/v1/cases/{cid}/escalate/", {"reason": "Need equipment"}, format="json").status_code == 200
    detail = api.get(f"/api/v1/cases/{cid}/", **PURPOSE).json()
    assert detail["current_level"] == "cell" and detail["can_act"] is False
    api.force_authenticate(ctx["other_leader"])
    assert api.get(f"/api/v1/cases/{cid}/", **PURPOSE).status_code == 404


# --- announcements ---------------------------------------------------------------------------------------
def test_announcement_reaches_area_and_respects_permissions(ctx):
    geo = ctx["geo"]
    a = publish_announcement(actor=ctx["sector"], unit=geo.sectors[1], title="Umuganda on Saturday",
                             body="Meet at the cell office.")
    recipients = set(Notification.objects.filter(related_id=str(a.public_id)).values_list("recipient", flat=True))
    assert ctx["leader"].pk in recipients and ctx["cell"].pk in recipients
    assert ctx["other_leader"].pk not in recipients

    with pytest.raises(PermissionDenied):  # emergency needs a dedicated capability
        publish_announcement(actor=ctx["sector"], unit=geo.sectors[1], title="x", body="y", priority="emergency")
    with pytest.raises(PermissionDenied):  # cannot announce outside own area
        publish_announcement(actor=ctx["leader"], unit=geo.village_b, title="x", body="y")


def test_announcements_visible_from_above(ctx, api):
    publish_announcement(actor=ctx["sector"], unit=ctx["geo"].sectors[1], title="Sector notice", body="b")
    api.force_authenticate(ctx["leader"])
    titles = [a["title"] for a in api.get("/api/v1/notifications/announcements/").json()["results"]]
    assert titles == ["Sector notice"]
    api.force_authenticate(ctx["other_leader"])
    assert api.get("/api/v1/notifications/announcements/").json()["count"] == 0


def test_inbox_lists_only_own_notifications(ctx, api):
    open_case(ctx)
    api.force_authenticate(ctx["leader"])
    inbox = api.get("/api/v1/notifications/inbox/").json()
    assert inbox["count"] >= 1
    assert api.post("/api/v1/notifications/inbox/read-all/").json()["updated"] == inbox["count"]
    assert api.get("/api/v1/notifications/inbox/unread-count/").json() == {"unread": 0}
