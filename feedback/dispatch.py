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
    from datetime import timedelta
    from django.db.models import Q
    from .notifications import STAGES

    pending = (
        Request.objects.exclude(status="done")
        .filter(Q(escalated_at=None) | Q(rating__location__hospital__staged=True, escalation_level__lt=3))
        .annotate(due=Coalesce("reopened_at", "created_at") + F("target"))
        .filter(due__lte=now)
    )
    count = 0
    for pk in pending.values_list("pk", flat=True):
        with transaction.atomic():
            task = pending.select_for_update().select_related("rating__location__hospital").filter(pk=pk).first()
            if not task:
                continue
            hospital = task.rating.location.hospital
            if not hospital.staged:
                if pending.filter(pk=pk, escalated_at=None).update(escalated_at=now):
                    notify(Event.objects.create(request_id=pk, action="Escalated to manager"))
                    count += 1
                continue
            # A previous broadcast already covered every management role.
            if task.escalated_at and not task.escalation_level:
                Request.objects.filter(pk=pk).update(escalation_level=3)
                continue
            for level, delay in enumerate((0, hospital.head_delay, hospital.it_delay), 1):
                if level <= task.escalation_level:
                    continue
                if now < task.due_at + timedelta(minutes=delay):
                    break
                changed = Request.objects.filter(
                    pk=pk, cycle=task.cycle, escalation_level=level-1,
                ).exclude(status="done").update(
                    escalation_level=level, escalated_at=task.escalated_at or now
                )
                if not changed:
                    break
                notify(Event.objects.create(
                    request=task, action=STAGES[level-1],
                    note=f"Visit {task.cycle} · Target +{delay} min"
                ))
                count += 1
    return count
