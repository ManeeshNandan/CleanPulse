from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db.models import Q, F
from django.urls import reverse
from django.utils import timezone
from .models import Alert
from .access import local_users


def managers(hospital):
    return (
        get_user_model()
        .objects.filter(
            Q(is_superuser=True)
            | Q(groups__name__in=["Housekeeping Managers", "Housekeeping Heads"]),
            is_active=True,
        )
        .filter(
            Q(is_superuser=True)
            | Q(pk__in=local_users(get_user_model().objects.all(), hospital))
        )
        .distinct()
    )


def staff(hospital):
    return (
        local_users(get_user_model().objects.all(), hospital)
        .filter(is_active=True, groups__name="Housekeeping Staff", is_superuser=False)
        .exclude(groups__name__in=["Housekeeping Managers", "Housekeeping Heads"])
    )


STAGES = ("L1 · Manager", "L2 · Housekeeping Head", "L3 · IT Manager")
ESCALATIONS = (*STAGES, "Escalated to manager")


def stage_users(hospital, stage):
    group = managers(hospital)
    if stage == STAGES[0]:
        return group.filter(groups__name="Housekeeping Managers", is_superuser=False).exclude(
            groups__name="Housekeeping Heads")
    if stage == STAGES[1]:
        return group.filter(groups__name="Housekeeping Heads", is_superuser=False)
    return group.filter(is_superuser=True)


def notify(event):
    task = event.request
    if event.action == "Started work":
        return
    management = task.queue == "manager" or event.action in STAGES or event.action in (
        "Escalated to manager",
        "No backup available",
        "Resolved",
    )
    users = (
        managers(task.rating.location.hospital)
        if management
        else staff(task.rating.location.hospital)
    )
    if event.action in STAGES:
        users = stage_users(task.rating.location.hospital, event.action)
        if not users.exists():
            users = managers(task.rating.location.hospital)
            event.note += " · No active recipient at this level. Management fallback."
            event.save(update_fields=["note"])
    if not management and task.assigned_to_id:
        users = users.filter(pk=task.assigned_to_id)
    if not management and not users.exists():
        management = True
        users = managers(task.rating.location.hospital)
    title = {
        "Feedback received": (
            "Manager review requested"
            if task.queue == "manager"
            else "Cleaning requested"
        ),
        "Escalated to manager": "Resolution overdue",
        "Resolved": "Request resolved",
        "Assigned": "Cleaning assigned to you",
        "Automatic reassignment": "Cleaning reassigned to you",
        "Released to shared queue": "Unattended request available",
        "Shift transfer": "Cleaning transferred to you",
    }.get(event.action, event.action)
    if event.action in STAGES:
        title = "Resolution overdue · " + event.action
    link = (
        settings.PUBLIC_BASE_URL
        + reverse("dashboard")
        + "?status=all&ticket="
        + str(task.public_id)
        + "#requests"
    )
    due = timezone.localtime(task.due_at).strftime("%d %b %Y %H:%M %Z")
    for user in users:
        state = "disabled"
        if settings.ALERT_EMAIL and task.status != "done":
            state = "queued" if user.email else "no address"
        Alert.objects.get_or_create(
            event=event,
            recipient=user,
            defaults=dict(
                management=management,
                title=title,
                state=state,
                wa_state="queued" if (
                    task.status != "done" and user.pk in settings.WA_USERS
                    and settings.WA_GATEWAY and settings.WA_TOKEN
                ) else "disabled",
                subject=f"CleanPulse · {task.reference} · {title}",
                body=f"{title}\n{task.reference} · {task.rating.location}\nResolution target: {due}\n\nOpen request\n{link}",
            ),
        )


def eligible(a):
    task = t = a.event.request
    allowed = (
        managers(task.rating.location.hospital)
        if a.management
        else staff(task.rating.location.hospital)
    )
    stale = (
        (t.reopened_at and a.event.created_at < t.reopened_at)
        or t.status == "done"
        or (
            a.event.action not in ESCALATIONS
            and (
                (t.status != "new" and a.event.action != "Shift transfer")
                or (a.event.action == "Shift transfer" and t.assigned_to_id != a.recipient_id)
                or t.events.filter(pk__gt=a.event_id)
                .exclude(action__in=(*ESCALATIONS, "No backup available"))
                .exists()
            )
        )
    )
    return not stale and allowed.filter(pk=a.recipient_id).exists()


def process(limit=100):
    now = timezone.now()
    # A worker may have stopped after SMTP acceptance. Require review before resending.
    Alert.objects.filter(state="sending", next_try__lte=now).update(
        state="uncertain", error="Worker stopped or timed out"
    )
    if not settings.ALERT_EMAIL:
        return 0
    due = Alert.objects.filter(state="queued", next_try__lte=now)
    sent = 0
    for pk in list(due.order_by("id").values_list("pk", flat=True)[:limit]):
        if not due.filter(pk=pk).update(
            state="sending",
            next_try=timezone.now() + timedelta(minutes=10),
            attempts=F("attempts") + 1,
        ):
            continue
        a = Alert.objects.select_related("recipient", "event__request").get(pk=pk)
        if not eligible(a) or not a.recipient.email:
            a.state = "skipped"
        else:
            try:
                if not settings.EMAIL_HOST or not settings.DEFAULT_FROM_EMAIL:
                    raise ValueError("SMTP configuration missing")
                if (
                    send_mail(
                        a.subject,
                        a.body,
                        settings.DEFAULT_FROM_EMAIL,
                        [a.recipient.email],
                    )
                    != 1
                ):
                    raise RuntimeError()
            except Exception as exc:
                a.error = type(exc).__name__
                a.state = "failed" if a.attempts >= 3 else "queued"
                a.next_try = timezone.now() + timedelta(minutes=5 * a.attempts)
            else:
                a.state = "accepted"
                a.accepted_at = timezone.now()
                a.error = ""
                sent += 1
        a.save(update_fields=["state", "accepted_at", "error", "next_try"])
    return sent
