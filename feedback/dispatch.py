from .notifications import notify
from .access import local_users
from django.db import transaction
from django.db.models.functions import Coalesce
from django.db.models import F
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Shift, Request, Event


def workers():
    return (
        get_user_model()
        .objects.filter(is_active=True, groups__name="Housekeeping Staff")
        .order_by("username")
    )


def roster(location):
    now = timezone.now()
    slot = (
        Shift.objects.filter(
            location=location,
            start__lte=now,
            end__gt=now,
            worker__in=local_users(workers(), location.hospital),
        )
        .select_related("worker")
        .first()
    )
    return slot.worker if slot else None


def escalate(now):
    pending = (
        Request.objects.exclude(status="done")
        .filter(escalated_at=None)
        .annotate(due=Coalesce("reopened_at", "created_at") + F("target"))
        .filter(due__lte=now)
    )
    count = 0
    for pk in pending.values_list("pk", flat=True):
        with transaction.atomic():
            if pending.filter(pk=pk).exclude(status="done").update(escalated_at=now):
                notify(
                    Event.objects.create(request_id=pk, action="Escalated to manager")
                )
                count += 1
    return count
