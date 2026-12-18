from datetime import timedelta
from uuid import UUID
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from .models import Event
from .notifications import notify, staff

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .access import rank, unit
from .models import CleaningRound, Handover, Request


@transaction.atomic
def transfer(request, hospital):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    reason = request.POST.get("reason", "").strip()
    worker = request.POST.get("worker", "")
    if not reason or len(reason) > 150 or "\x00" in reason:
        return HttpResponse("Enter a reason of 1–150 characters.", status=400)
    if not worker.isascii() or not worker.isdigit() or len(worker) > 18:
        return HttpResponse(status=400)
    try:
        key = UUID(request.POST["transfer"])
    except (KeyError, ValueError):
        return HttpResponse(status=400)
    task = get_object_or_404(
        Request.objects.select_for_update(), public_id=key,
        rating__location__hospital=hospital, queue="staff"
    )
    latest = task.events.order_by("-pk").values_list("pk", flat=True).first() or 0
    if (task.status == "done" or str(latest) != request.POST.get("version")
            or str(task.assigned_to_id or 0) != request.POST.get("owner")):
        return HttpResponse("Assignment changed. Refresh handover before transferring.", status=409)
    target = get_object_or_404(staff(hospital), pk=worker)
    if task.assigned_to_id == target.pk:
        return HttpResponse("Choose another staff member.", status=400)
    previous = task.assigned_to
    names = f"{previous or 'Shared queue'} → {target}"
    if len(names) > 145:
        names = f"User #{task.assigned_to_id or 0} → User #{target.pk}"
    task.assigned_to = target
    task.waiting_since = timezone.now()
    task.save(update_fields=["assigned_to", "waiting_since"])
    notify(Event.objects.create(
        request=task, actor=request.user, action="Shift transfer",
        note=f"{names} · {reason}"
    ))
    messages.success(request, f"{task.reference} assigned to {target}. Deadline unchanged.")
    return redirect("/handover/#work")


@login_required
@require_http_methods(["GET", "POST"])
def handover(request):
    role = "staff" if rank(request.user) == "Staff" else "manager"
    hospital = unit(request)
    notes = Handover.objects.filter(hospital=hospital)
    now = timezone.now()
    if request.method == "POST":
        if request.POST.get("hospital") != str(hospital.pk):
            return HttpResponse("Hospital changed. Reload the handover.", status=409)
        if "transfer" in request.POST:
            return transfer(request, hospital)
        if "ack" in request.POST:
            key = request.POST["ack"]
            if not key.isascii() or not key.isdigit() or len(key) > 18:
                return HttpResponse(status=400)
            changed = notes.filter(pk=key, received=None).exclude(
                author=request.user
            ).update(received=now, received_by=request.user)
            if not changed:
                return HttpResponse("Note is unavailable or already acknowledged.", status=409)
            messages.success(request, "Receipt recorded. Assignments are unchanged.")
        else:
            text = request.POST.get("note", "").strip()
            if not text or len(text) > 400 or "\x00" in text:
                return HttpResponse("Enter a note of 1–400 characters.", status=400)
            notes.create(hospital=hospital, author=request.user, note=text)
            messages.success(request, "Note posted to the hospital housekeeping team.")
        return redirect("handover")

    tasks = Request.objects.filter(
        rating__location__hospital=hospital, queue="staff"
    ).exclude(status="done").annotate(version=Max("events__pk")).select_related("rating__location", "assigned_to")
    visits = CleaningRound.objects.filter(
        location__hospital=hospital, completed=None, cancelled=None,
        starts__lte=now, due__gte=now-timedelta(hours=24),
    ).select_related("location", "assigned").prefetch_related("transfers")
    work = [dict(place=t.rating.location, label=t.reference, due=t.due_at,
                 task=t, owner=t.assigned_to, url=f"/?ticket={t.public_id}#requests")
            for t in tasks]
    task_count = len(work)
    work.extend(dict(visit=v, place=v.location, label=f"Round #{v.pk}", due=v.due,
                     owner=v.assigned, url="/rounds/?view=open") for v in visits)
    work.sort(key=lambda item: item["due"])
    history = request.GET.get("tab") == "received"
    pending = notes.filter(received=None).count()
    entries = notes.filter(received__isnull=not history).select_related("author", "received_by")
    if history:
        entries = entries.order_by("-received", "-pk")
    return render(request, "feedback/handover.html", dict(
        role=role, workers=staff(hospital).order_by("username") if role=="manager" else [], hospital=hospital, now=now, pending=pending, history=history,
        entries=Paginator(entries, 10).get_page(request.GET.get("page")),
        tasks=task_count, rounds=len(work)-task_count,
        overdue=sum(item["due"] < now for item in work),
        work=Paginator(work, 20).get_page(request.GET.get("work")),
    ))
