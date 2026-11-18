"""
Service requests and the workflow engine (Phase 7, Module 3).

* A ``ServiceWorkflow`` is an ordered list of ``WorkflowStep``s. Each step is
  decided at ONE administrative level, so a request only passes through the
  levels that its workflow names (not all five).
* A ``ServiceType`` is what citizens apply for. Its ``outcome`` says whether
  the final step makes a local administrative decision or must REFER the
  request to the competent institution. Imboni never pretends to issue
  documents reserved for other institutions.
"""
import secrets
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import PublicIdModel, TimeStampedModel
from apps.geography.models import AdministrativeLevel


class ServiceCategory(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=120)

    class Meta:
        verbose_name_plural = "service categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class ServiceWorkflow(TimeStampedModel):
    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    def first_step(self):
        return self.steps.order_by("position").first()


class WorkflowStep(models.Model):
    workflow = models.ForeignKey(ServiceWorkflow, on_delete=models.CASCADE, related_name="steps")
    position = models.PositiveSmallIntegerField()
    code = models.SlugField(max_length=60)
    name = models.CharField(max_length=120)
    handling_level = models.CharField(
        max_length=20, choices=[c for c in AdministrativeLevel.choices if c[0] != "province"])
    required_capability = models.CharField(max_length=100, default="services.process")
    can_refer = models.BooleanField(default=False)

    class Meta:
        ordering = ["workflow", "position"]
        constraints = [
            models.UniqueConstraint(fields=["workflow", "position"], name="step_unique_position"),
            models.UniqueConstraint(fields=["workflow", "code"], name="step_unique_code"),
        ]

    def __str__(self):
        return f"{self.workflow.code}#{self.position} {self.name} ({self.handling_level})"

    def next_step(self):
        return self.workflow.steps.filter(position__gt=self.position).order_by("position").first()


class ServiceType(TimeStampedModel):
    class Outcome(models.TextChoices):
        LOCAL_DECISION = "local_decision", "Decided by the local administration"
        REFERRAL = "referral", "Verified locally, then referred to the competent institution"

    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="service_types")
    workflow = models.ForeignKey(ServiceWorkflow, on_delete=models.PROTECT, related_name="service_types")
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    competent_institution = models.CharField(
        max_length=160, blank=True, help_text="Institution that issues the final document, for referral services.")
    citizen_can_apply = models.BooleanField(default=True)
    requires_verified_identity = models.BooleanField(default=False)
    is_sensitive = models.BooleanField(default=False, help_text="Visible only with cases.view_sensitive.")
    required_documents = models.JSONField(default=list, blank=True, help_text="List of document descriptions.")
    form_fields = models.JSONField(
        default=list, blank=True, help_text='List of {"name": ..., "label": ..., "required": true}.')
    is_active = models.BooleanField(default=True)
    is_demo = models.BooleanField(default=False, help_text="Example configuration, not an official service.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.outcome == self.Outcome.REFERRAL and not self.competent_institution:
            raise ValidationError({"competent_institution": "Referral services must name the competent institution."})


def _request_reference():
    return f"IMB-{timezone.now():%Y}-{secrets.token_hex(3).upper()}"


class ServiceRequest(TimeStampedModel, PublicIdModel):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        IN_PROGRESS = "in_progress", "In progress"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        REFERRED = "referred", "Referred to the competent institution"
        CANCELLED = "cancelled", "Cancelled"

    class Channel(models.TextChoices):
        PORTAL = "portal", "Citizen portal"
        OFFICE = "office", "At an administrative office"
        OFFLINE_SYNC = "offline_sync", "Captured offline and synchronised"

    OPEN_STATUSES = {Status.SUBMITTED, Status.IN_PROGRESS}

    reference = models.CharField(max_length=20, unique=True, default=_request_reference, editable=False)
    service_type = models.ForeignKey(ServiceType, on_delete=models.PROTECT, related_name="requests")
    applicant = models.ForeignKey("registry.Citizen", on_delete=models.PROTECT, related_name="service_requests")
    village = models.ForeignKey("geography.Village", on_delete=models.PROTECT, related_name="+",
                                help_text="Applicant's village at submission; decides who handles the request.")
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    channel = models.CharField(max_length=15, choices=Channel.choices)
    client_reference = models.UUIDField(null=True, blank=True, unique=True)
    form_data = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    current_step = models.ForeignKey(WorkflowStep, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="+")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="assigned_requests")
    decision_note = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "village"])]
        constraints = [
            models.CheckConstraint(
                condition=(Q(status__in=["submitted", "in_progress"]) & Q(current_step__isnull=False)
                           & Q(closed_at__isnull=True))
                | (~Q(status__in=["submitted", "in_progress"]) & Q(current_step__isnull=True)
                   & Q(closed_at__isnull=False)),
                name="request_open_has_step_closed_has_date",
            ),
        ]

    def __str__(self):
        return self.reference

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES


class RequestStatusHistory(models.Model):
    """Append-only trail of every action on a request."""

    request = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="history")
    action = models.CharField(max_length=20)
    from_status = models.CharField(max_length=12, blank=True)
    to_status = models.CharField(max_length=12)
    step = models.ForeignKey(WorkflowStep, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="+")
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "request status history"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Request history is append-only.")
        super().save(*args, **kwargs)


class Referral(TimeStampedModel, PublicIdModel):
    """
    A request or case handed to the competent institution. Tracked manually
    until an approved integration exists (Phase 11).
    """

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        ACKNOWLEDGED = "acknowledged", "Acknowledged by the institution"
        COMPLETED = "completed", "Completed by the institution"
        DECLINED = "declined", "Declined by the institution"

    request = models.ForeignKey(ServiceRequest, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="referrals")
    case = models.ForeignKey("cases.Case", on_delete=models.PROTECT, null=True, blank=True,
                             related_name="referrals")
    institution = models.CharField(max_length=160)
    reason = models.TextField()
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.SENT)
    external_reference = models.CharField(max_length=100, blank=True)
    referred_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(request__isnull=False) & Q(case__isnull=True))
                | (Q(request__isnull=True) & Q(case__isnull=False)),
                name="referral_exactly_one_subject",
            ),
        ]


def _document_path(instance, filename):
    # Never use the uploaded file name in the storage path.
    return f"private/documents/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{instance.extension}"


class Document(TimeStampedModel, PublicIdModel):
    class Kind(models.TextChoices):
        SUPPORTING = "supporting", "Supporting document"
        DECISION = "decision", "Decision letter"

    request = models.ForeignKey(ServiceRequest, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="documents")
    case = models.ForeignKey("cases.Case", on_delete=models.PROTECT, null=True, blank=True,
                             related_name="documents")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.SUPPORTING)
    description = models.CharField(max_length=200, blank=True)
    file = models.FileField(upload_to=_document_path, max_length=255)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    extension = ""  # set before saving, used by _document_path

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(request__isnull=False) & Q(case__isnull=True))
                | (Q(request__isnull=True) & Q(case__isnull=False)),
                name="document_exactly_one_subject",
            ),
        ]


class DocumentReview(models.Model):
    """An officer's acceptance or rejection of a supporting document."""

    class Outcome(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
