"""
Demonstration service catalogue (``is_demo=True``).

These show how the workflow engine is configured. They are NOT an official
list of Rwandan administrative services: the real catalogue, each service's
legal basis and its competent institution must be defined with the
responsible authorities before a pilot.
"""
from django.db import transaction

from .models import ServiceCategory, ServiceType, ServiceWorkflow, WorkflowStep

CATEGORIES = {
    "local-administration": "Local administration",
    "education": "Education",
    "civil-documents": "Civil documents (referral)",
    "social-protection": "Social protection",
    "land": "Land (referral)",
}

WORKFLOWS = {
    "village-then-cell": ("Village review, cell decision", [
        ("village-review", "Village leader review", "village", False),
        ("cell-decision", "Cell executive decision", "cell", False),
    ]),
    "village-cell-sector": ("Village, cell and sector review", [
        ("village-review", "Village leader review", "village", False),
        ("cell-review", "Cell verification", "cell", False),
        ("sector-decision", "Sector decision", "sector", False),
    ]),
    "verify-and-refer": ("Local verification, then referral", [
        ("village-check", "Village residence check", "village", False),
        ("cell-verification", "Cell identity verification and referral", "cell", True),
    ]),
    "cell-only": ("Cell decision", [
        ("cell-decision", "Cell executive decision", "cell", True),
    ]),
}

SERVICE_TYPES = [
    dict(code="demo-residence-confirmation", name="Residence confirmation (demo)",
         category="local-administration", workflow="village-then-cell", outcome="local_decision",
         description="Local confirmation that the applicant lives in the village. Demonstration configuration.",
         form_fields=[{"name": "purpose", "label": "What the confirmation is for", "required": True}],
         required_documents=["Identity document"]),
    dict(code="demo-education-support", name="Education support application (demo)",
         category="education", workflow="village-cell-sector", outcome="local_decision",
         requires_verified_identity=True,
         form_fields=[{"name": "student_name", "label": "Student name", "required": True},
                      {"name": "school", "label": "School", "required": True},
                      {"name": "support_needed", "label": "Support requested", "required": True}],
         required_documents=["School enrolment letter"]),
    dict(code="demo-civil-document-referral", name="Civil document request: verify and refer (demo)",
         category="civil-documents", workflow="verify-and-refer", outcome="referral",
         competent_institution="IremboGov / competent civil registration authority",
         description="Imboni checks identity and residence locally; the document itself is issued by the "
                     "competent institution, never by Imboni.",
         form_fields=[{"name": "document_requested", "label": "Document requested", "required": True}]),
    dict(code="demo-social-support-referral", name="Social support request (demo)",
         category="social-protection", workflow="cell-only", outcome="local_decision", is_sensitive=True,
         citizen_can_apply=False,
         form_fields=[{"name": "situation", "label": "Household situation", "required": True}]),
    dict(code="demo-land-matter-referral", name="Land matter: local check and referral (demo)",
         category="land", workflow="verify-and-refer", outcome="referral",
         competent_institution="Competent land administration office",
         form_fields=[{"name": "parcel_upi", "label": "Parcel UPI (as stated by applicant)", "required": True},
                      {"name": "matter", "label": "Description of the matter", "required": True}]),
]


@transaction.atomic
def bootstrap_services() -> None:
    cats = {code: ServiceCategory.objects.update_or_create(code=code, defaults={"name": name})[0]
            for code, name in CATEGORIES.items()}
    flows = {}
    for code, (name, steps) in WORKFLOWS.items():
        wf, _ = ServiceWorkflow.objects.update_or_create(code=code, defaults={"name": name})
        if not wf.service_types.filter(requests__isnull=False).exists():  # never rewrite a workflow in use
            wf.steps.all().delete()
            for pos, (s_code, s_name, level, can_refer) in enumerate(steps, start=1):
                WorkflowStep.objects.create(workflow=wf, position=pos, code=s_code, name=s_name,
                                            handling_level=level, can_refer=can_refer)
        flows[code] = wf
    for spec in SERVICE_TYPES:
        spec = dict(spec)
        code = spec.pop("code")
        spec["category"] = cats[spec["category"]]
        spec["workflow"] = flows[spec["workflow"]]
        ServiceType.objects.update_or_create(code=code, defaults={**spec, "is_demo": True})
