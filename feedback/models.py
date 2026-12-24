from django.utils import timezone
from datetime import timedelta
import uuid
from django.conf import settings
from django.db import models
from django.core.validators import MaxLengthValidator


class Hospital(models.Model):
    brand_name = models.CharField(max_length=36, blank=True, verbose_name="Display name")
    brand_mark = models.CharField(max_length=1, default="✳", choices=[
        ("✳", "✳  Star"), ("♥", "♥  Heart"), ("◆", "◆  Diamond"), ("✦", "✦  Spark")])
    brand_color = models.CharField(max_length=7, default="#08776c", choices=[
        ("#08776c", "Teal"), ("#1857a4", "Blue"), ("#6941a5", "Violet"), ("#973953", "Berry")])
    show_sentiment = models.BooleanField(default=True)
    show_trend = models.BooleanField(default=True)
    show_hotspots = models.BooleanField(default=True)

    round_buffer = models.PositiveSmallIntegerField(default=15)
    auto_reassign = models.BooleanField(default=False)
    unattended_minutes = models.PositiveSmallIntegerField(default=10)
    staged = models.BooleanField(default=False)
    head_delay = models.PositiveSmallIntegerField(default=30)
    it_delay = models.PositiveSmallIntegerField(default=90)
    receipt_minutes = models.PositiveSmallIntegerField(default=15)
    inspection_minutes = models.PositiveSmallIntegerField(default=60)
    name = models.CharField(max_length=100, unique=True)
    scale = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hospital = models.ForeignKey(Hospital, on_delete=models.PROTECT)


class Location(models.Model):
    require_photos = models.BooleanField(default=False)
    feedback_enabled = models.BooleanField(default=True)
    checklist = models.JSONField(default=list, blank=True, editable=False)
    hospital = models.ForeignKey(Hospital, on_delete=models.PROTECT, default=1)

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    building = models.CharField(max_length=100, blank=True)
    floor = models.CharField(max_length=60, blank=True)
    target = models.DurationField(default=timedelta(minutes=30))

    @property
    def minutes(self):
        return int(self.target.total_seconds() / 60)

    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["building", "floor", "name"]

    def __str__(self):
        return " · ".join(filter(None, [self.name, self.building, self.floor]))


class Rating(models.Model):
    selected_label = models.CharField(max_length=40, blank=True)
    selected_face = models.CharField(max_length=12, blank=True)

    class Score(models.IntegerChoices):
        POOR = 1, "Poor"
        FAIR = 2, "Average"
        GOOD = 3, "Good"

    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="ratings"
    )
    score = models.PositiveSmallIntegerField(choices=Score.choices)
    comment = models.CharField(max_length=300, blank=True)
    submission_id = models.UUIDField(unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(score__in=[1, 2, 3]), name="valid_rating_score"
            )
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.location} — {self.get_score_display()}"


class Request(models.Model):
    require_photos = models.BooleanField(default=False)
    waiting_since = models.DateTimeField(null=True, blank=True)
    reassigned_at = models.DateTimeField(null=True, blank=True)
    escalation_level = models.PositiveSmallIntegerField(default=0)
    completed_tasks = models.JSONField(default=list, blank=True, editable=False)
    cycle = models.PositiveIntegerField(default=1)
    reopened_at = models.DateTimeField(null=True)
    verified_at = models.DateTimeField(null=True)

    @property
    def due_at(self):
        return (self.reopened_at or self.created_at) + self.target

    class Queue(models.TextChoices):
        STAFF = "staff", "Housekeeping"
        MANAGER = "manager", "Housekeeping manager"

    class Status(models.TextChoices):
        NEW = "new", "New"
        ACTIVE = "active", "In progress"
        DONE = "done", "Resolved"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    target = models.DurationField(default=timedelta(minutes=30))
    escalated_at = models.DateTimeField(null=True, blank=True)
    rating = models.OneToOneField(
        Rating, on_delete=models.PROTECT, related_name="service_request"
    )
    queue = models.CharField(max_length=10, choices=Queue.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["queue", "status"])]

    @property
    def reference(self):
        return "CP-" + str(self.public_id).split("-")[0].upper()


class Event(models.Model):
    request = models.ForeignKey(
        Request, on_delete=models.CASCADE, related_name="events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )
    action = models.CharField(max_length=50)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Shift(models.Model):
    location = models.ForeignKey(
        Location, on_delete=models.CASCADE, related_name="shifts"
    )
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    start = models.DateTimeField()
    end = models.DateTimeField()

    class Meta:
        ordering = ["start"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")), name="positive_shift"
            )
        ]


class Evidence(models.Model):
    cycle = models.PositiveIntegerField(default=1)
    request = models.ForeignKey(
        Request, on_delete=models.CASCADE, related_name="photos"
    )
    stage = models.CharField(
        max_length=6, choices=[("before", "Before"), ("after", "After")]
    )
    image = models.BinaryField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["request", "cycle", "stage"], name="photo_per_cycle_stage"
            )
        ]


class Alert(models.Model):
    wa_state = models.CharField(max_length=16, default="disabled", db_index=True)
    wa_updated = models.DateTimeField(null=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    management = models.BooleanField()
    title = models.CharField(max_length=90)
    read_at = models.DateTimeField(null=True)
    state = models.CharField(max_length=16, default="disabled", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    next_try = models.DateTimeField(default=timezone.now)
    accepted_at = models.DateTimeField(null=True)
    error = models.CharField(max_length=100, blank=True)
    subject = models.CharField(max_length=180)
    body = models.TextField()

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "recipient"], name="unique_event_alert"
            )
        ]


class WorkerStatus(models.Model):
    started = models.DateTimeField()
    completed = models.DateTimeField(null=True)
    accepted = models.PositiveIntegerField(default=0)


class Inspection(models.Model):
    require_photos = models.BooleanField(default=False)
    completed_tasks = models.JSONField(default=list, blank=True, editable=False)
    request = models.ForeignKey(
        Request, on_delete=models.PROTECT, related_name="checks"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True
    )
    cycle = models.PositiveIntegerField()
    worker = models.CharField(max_length=150, blank=True)
    started_at = models.DateTimeField(null=True)
    completed = models.DateTimeField(null=True)
    deadline = models.DateTimeField()
    escalated_at = models.DateTimeField(null=True)
    checked = models.DateTimeField(auto_now_add=True)
    passed = models.BooleanField()
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-checked"]
        constraints = [
            models.UniqueConstraint(
                fields=["request", "cycle"], name="one_inspection_per_cycle"
            )
        ]


class Issue(models.Model):
    class Kind(models.TextChoices):
        FLOOR = "floor", "Dirty floor"
        ODOUR = "odour", "Bad smell"
        BIN = "bin", "Full bin"
        SUPPLIES = "supplies", "Missing supplies"
        SPILL = "spill", "Wet floor"
        SURFACE = "surface", "Dirty surfaces"
        OTHER = "other", "Other"

    rating = models.ForeignKey(Rating, on_delete=models.CASCADE, related_name="issues")
    kind = models.CharField(max_length=12, choices=Kind.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["rating", "kind"], name="one_issue_kind_per_rating"
            )
        ]
        ordering = ["kind"]


class CleaningRound(models.Model):
    original = models.OneToOneField(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="repeat_visit",
    )
    reviewed = models.DateTimeField(null=True, blank=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="round_reviews",
    )
    review_note = models.CharField(max_length=200, blank=True)
    repeat_required = models.BooleanField(default=False)

    @property
    def outcome(self):
        if not self.completed:
            return ""
        if not self.reviewed:
            return "Awaiting inspection"
        return "Repeat requested" if self.repeat_required else "Approved"

    completed_tasks = models.JSONField(default=list, blank=True, editable=False)
    batch = models.UUIDField(db_index=True, default=uuid.uuid4)
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    starts = models.DateTimeField(db_index=True)
    due = models.DateTimeField()
    assigned = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="assigned_rounds",
    )
    instructions = models.CharField(max_length=200, blank=True)
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="planned_rounds",
    )
    completed = models.DateTimeField(null=True)
    cleaner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="completed_rounds",
    )
    note = models.CharField(max_length=200, blank=True)
    cancelled = models.DateTimeField(null=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="cancelled_rounds",
    )

    class Meta:
        ordering = ["starts", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["location", "starts"],
                condition=models.Q(cancelled=None),
                name="unique_live_round",
            ),
            models.CheckConstraint(
                condition=models.Q(due__gt=models.F("starts")),
                name="positive_round_duration",
            ),
        ]

    def state(self, now):
        if self.cancelled:
            return "Cancelled"
        if self.completed:
            return "On time" if self.completed <= self.due else "Late"
        if now < self.starts:
            return "Upcoming"
        if now <= self.due:
            return "Due now"
        return "Missed" if now > self.due + timedelta(hours=24) else "Overdue"


class ReviewDigest(models.Model):
    destination = models.EmailField(blank=True)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    issue = models.CharField(max_length=120, blank=True)
    rejected = models.BooleanField(default=False)
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    day = models.DateField()
    created = models.DateTimeField(auto_now_add=True)
    accepted = models.DateTimeField(null=True)
    complaints = models.PositiveIntegerField()
    rounds = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["hospital", "recipient", "day"], name="daily_review_digest"
            )
        ]


class Handover(models.Model):
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=400)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
        related_name="received_handovers",
    )
    received = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created", "-pk"]


class RoundTransfer(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    acknowledged = models.DateTimeField(null=True, blank=True)
    visit = models.ForeignKey(CleaningRound, on_delete=models.CASCADE, related_name="transfers")
    previous = models.CharField(max_length=150)
    incoming = models.CharField(max_length=150)
    manager = models.CharField(max_length=150)
    reason = models.CharField(max_length=150)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]


class PushDevice(models.Model):
    session = models.OneToOneField("sessions.Session", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE)
    endpoint = models.URLField(max_length=2048, unique=True)
    keys = models.JSONField()
    cursor = models.PositiveBigIntegerField(default=0)


class ReportSchedule(models.Model):
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    frequencies = models.JSONField(default=list)
    destination = models.EmailField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["hospital", "user"], name="one_report_schedule")]


class ReportDelivery(models.Model):
    schedule = models.ForeignKey(ReportSchedule, on_delete=models.CASCADE)
    frequency = models.CharField(max_length=10)
    start = models.DateField()
    created = models.DateTimeField(auto_now_add=True)
    state = models.CharField(max_length=16, default="sending")
    body = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["schedule", "frequency", "start"],
                                                name="one_report_delivery")]


class FormTraffic(models.Model):
    location = models.ForeignKey(Location, on_delete=models.CASCADE)
    day = models.DateField()
    qr = models.PositiveIntegerField(default=0)
    direct = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["location", "day"], name="daily_form_traffic")]


class Supply(models.Model):
    hospital = models.ForeignKey(Hospital, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    unit = models.CharField(max_length=24)
    balance = models.PositiveIntegerField(default=0)
    threshold = models.PositiveIntegerField(default=0)
    pending = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["hospital", "name"], name="unique_supply")]


class StockEntry(models.Model):
    supply = models.ForeignKey(Supply, related_name="entries", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=20)
    quantity = models.PositiveIntegerField()
    balance = models.PositiveIntegerField()
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)


class CleaningAudit(models.Model):
    plan = models.ForeignKey("AuditPlan", null=True, on_delete=models.PROTECT)
    scheduled_for = models.DateField(null=True)
    due_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    @property
    def timing(self):
        if not self.due_at:
            return ""
        if self.verified_at:
            return "Verified late" if self.verified_at > self.due_at else "Verified on time"
        return "Overdue" if timezone.now() > self.due_at else "Within target"

    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    department = models.CharField(max_length=80)
    auditor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    results = models.JSONField()
    passed = models.PositiveIntegerField()
    total = models.PositiveIntegerField()
    instruction = models.CharField(max_length=300, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              null=True, related_name="audit_actions")
    state = models.CharField(max_length=12, default="passed")
    history = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=0)


class AuditPlan(models.Model):
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    department = models.CharField(max_length=80)
    frequency = models.CharField(max_length=8, choices=[
        ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")])
    first = models.DateField()
    due = models.DateField(db_index=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["location", "department", "frequency"],
                                               name="unique_audit_plan")]


class DisplayDevice(models.Model):
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE)
    location = models.ForeignKey(Location, null=True, on_delete=models.PROTECT)
    name = models.CharField(max_length=64)
    code_hash = models.CharField(max_length=64, unique=True, null=True)
    token = models.UUIDField(unique=True, null=True)
    expires = models.DateTimeField()
    last_seen = models.DateTimeField(null=True)
    revoked = models.BooleanField(default=False)
