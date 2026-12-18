from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .access import rank, unit
from .models import CleaningRound, Handover, Request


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
    ).exclude(status="done").select_related("rating__location", "assigned_to")
    visits = CleaningRound.objects.filter(
        location__hospital=hospital, completed=None, cancelled=None,
        starts__lte=now, due__gte=now-timedelta(hours=24),
    ).select_related("location", "assigned")
    work = [dict(place=t.rating.location, label=t.reference, due=t.due_at,
                 owner=t.assigned_to, url=f"/?ticket={t.public_id}#requests")
            for t in tasks]
    task_count = len(work)
    work.extend(dict(place=v.location, label=f"Round #{v.pk}", due=v.due,
                     owner=v.assigned, url="/rounds/?view=open") for v in visits)
    work.sort(key=lambda item: item["due"])
    history = request.GET.get("tab") == "received"
    pending = notes.filter(received=None).count()
    entries = notes.filter(received__isnull=not history).select_related("author", "received_by")
    if history:
        entries = entries.order_by("-received", "-pk")
    return render(request, "feedback/handover.html", dict(
        role=role, hospital=hospital, now=now, pending=pending, history=history,
        entries=Paginator(entries, 10).get_page(request.GET.get("page")),
        tasks=task_count, rounds=len(work)-task_count,
        overdue=sum(item["due"] < now for item in work),
        work=Paginator(work, 20).get_page(request.GET.get("work")),
    ))
