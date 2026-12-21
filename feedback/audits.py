from .audit_plans import following, manage, benchmarks
from .models import AuditPlan
import csv
from uuid import UUID
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .access import unit
from .models import CleaningAudit, Location
from .notifications import staff
from .views import role, csv_safe

DEFAULTS = ["Floor clean and dry", "Surfaces clean", "Waste removed"]
ACTIVE = ("open", "review")


def checklist(site):
    return site.checklist or DEFAULTS


def snapshot(site):
    return signing.dumps([site.pk, checklist(site)], salt="audit")


@transaction.atomic
def record(request, sites, workers):
    post = request.POST
    try:
        pk, tasks = signing.loads(post.get("sheet", ""), salt="audit")
    except signing.BadSignature:
        return HttpResponseBadRequest("Invalid checklist.")
    site = get_object_or_404(sites.select_for_update(), pk=pk)
    if tasks != checklist(site):
        return HttpResponse("Checklist changed. Refresh before submitting.", status=409)
    department = " ".join(post.get("department", "").split())
    answers = [post.get(f"q{i}") for i in range(len(tasks))]
    if not 1 <= len(department) <= 80 or any(a not in ("pass", "fail") for a in answers):
        return HttpResponseBadRequest("Enter a department and answer every check.")
    action = {}
    if "fail" in answers:
        note = post.get("instruction", "").strip()
        worker = post.get("worker", "")
        if not 1 <= len(note) <= 300 or not worker.isdecimal() or len(worker) > 18:
            return HttpResponseBadRequest("Failed checks require instructions and a staff member.")
        hours = post.get("hours", "24")
        if not hours.isdecimal() or len(hours) > 3 or not 1 <= int(hours) <= 720:
            return HttpResponseBadRequest("Choose 1 to 720 hours.")
        action = dict(due_at=timezone.now()+timedelta(hours=int(hours)), state="open", owner=get_object_or_404(workers, pk=worker), instruction=note)
    if post.get("plan"):
        raw = post["plan"]
        if not raw.isdecimal() or len(raw)>18:
            return HttpResponseBadRequest()
        plan = get_object_or_404(AuditPlan, pk=raw, location=site)
        today = timezone.localdate()
        if (department != plan.department or plan.due > today or
                post.get("scheduled_for") != plan.due.isoformat() or
                not AuditPlan.objects.filter(pk=plan.pk, active=True, due=plan.due).update(
                    due=following(plan,today))):
            return HttpResponse("Schedule changed. Refresh the audit list.", status=409)
        action.update(plan=plan, scheduled_for=plan.due)
    CleaningAudit.objects.create(location=site, department=department, auditor=request.user,
        results=list(zip(tasks, answers)), passed=answers.count("pass"), total=len(tasks), **action)
    messages.success(request, "Audit recorded.")
    return redirect("audits")


def transition(request, rows, current):
    post = request.POST
    raw = post.get("audit", "")
    if not raw.isdecimal() or len(raw) > 18:
        return HttpResponseBadRequest()
    audit = get_object_or_404(rows, pk=raw)
    operation = post.get("action")
    changes = {}
    if current == "manager" and operation == "reassign":
        raw = post.get("worker", "")
        if not raw.isdecimal() or len(raw) > 18:
            return HttpResponseBadRequest("Choose another staff member.")
        new = get_object_or_404(staff(unit(request)), pk=raw)
        if new.pk == audit.owner_id:
            return HttpResponseBadRequest("Choose another staff member.")
        required, target = "open", "open"
        changes["owner"] = new
    elif current == "staff" and operation == "submit":
        required, target = "open", "review"
    elif current == "manager" and operation in ("verify", "return"):
        required, target = "review", "verified" if operation == "verify" else "open"
    else:
        raise PermissionDenied
    note = post.get("note", "").strip()
    if len(note) > 300 or (target != "verified" and not note):
        return HttpResponseBadRequest("Provide a note of up to 300 characters.")
    if operation == "reassign":
        note = f"{audit.owner} → {new} · {note}"
    if target == "verified":
        changes["verified_at"] = timezone.now()
    event = dict(actor=request.user.username, action=operation, note=note,
                 time=timezone.localtime().isoformat(timespec="minutes"))
    if (str(audit.revision) != post.get("revision") or
            not rows.filter(pk=audit.pk, state=required, revision=audit.revision).update(
                history=audit.history+[event], state=target, revision=audit.revision+1, **changes)):
        return HttpResponse("Action changed. Refresh before trying again.", status=409)
    return redirect("audits")


def export_audits(rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="housekeeping-audits.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Audit", "Scheduled for", "Created", "Department", "Location", "Auditor", "Check",
                     "Result", "Action", "Assigned to", "Status", "Deadline", "Verified", "Timing", "History"])
    for a in rows.iterator():
        history = "\n".join(f"{e['time']} {e['actor']} {e['action']} {e['note']}" for e in a.history)
        for task, result in a.results:
            writer.writerow(map(csv_safe, [a.pk, a.scheduled_for, timezone.localtime(a.created).isoformat(),
                a.department, a.location.name, a.auditor.username, task, result, a.instruction,
                a.owner.username if a.owner else "", a.state,
                timezone.localtime(a.due_at).isoformat() if a.due_at else "",
                timezone.localtime(a.verified_at).isoformat() if a.verified_at else "",
                a.timing, history]))
    return response


@login_required
@require_http_methods(["GET", "POST"])
def audits(request):
    hospital = unit(request)
    current = role(request.user)
    sites = Location.objects.filter(hospital=hospital, active=True)
    workers = staff(hospital)
    plans = AuditPlan.objects.filter(location__in=sites).select_related("location").order_by("due","pk")
    rows = CleaningAudit.objects.filter(location__hospital=hospital)
    if current == "staff":
        rows = rows.filter(owner=request.user)
    if request.method == "POST":
        if request.POST.get("action") in ("schedule", "pause", "resume"):
            if current != "manager":
                raise PermissionDenied
            return manage(request, sites, plans)
        if request.POST.get("action") == "record":
            if current != "manager":
                raise PermissionDenied
            return record(request, sites, workers)
        return transition(request, rows, current)
    recent = rows.filter(created__gte=timezone.now()-timedelta(days=30))
    if request.GET.get("format") == "csv":
        if current != "manager":
            raise PermissionDenied
        return export_audits(recent.select_related("location","auditor","owner").order_by("-pk"))
    stats = {}
    if current == "manager":
        for item in recent.values("department").annotate(n=Sum("passed"), d=Sum("total")):
            key = item["department"].casefold()
            stats.setdefault(key, [0, 0, item["department"]])
            stats[key][0] += item["n"]
            stats[key][1] += item["d"]
    site = None
    if current == "manager":
        key = request.GET.get("site")
        try:
            site = get_object_or_404(sites, public_id=UUID(key)) if key else sites.first()
        except ValueError:
            return HttpResponseBadRequest("Invalid location.")
    selected = None
    if current == "manager" and request.GET.get("plan"):
        raw = request.GET["plan"]
        if not raw.isdecimal() or len(raw)>18:
            return HttpResponseBadRequest()
        selected = get_object_or_404(plans, pk=raw, active=True, due__lte=timezone.localdate())
        site = selected.location
    full = rows.select_related("location", "owner", "auditor").order_by("-pk")
    pending = full.filter(state__in=ACTIVE).order_by("due_at", "pk")
    overdue = pending.filter(due_at__lt=timezone.now())
    late_only = request.GET.get("late") == "1"
    return render(request, "feedback/audits.html", dict(
        plans=plans if current=="manager" else [], selected=selected, today=timezone.localdate(),
        benchmarks=benchmarks(hospital, request.user.is_superuser) if current=="manager" else [],
        role=current, sites=sites, site=site, tasks=checklist(site) if site else [],
        sheet=snapshot(site) if site else "", workers=workers, stats=sorted(stats.items()),
        overdue=overdue.count(), late_only=late_only,
        pending=overdue if late_only else pending, closed=full.exclude(state__in=ACTIVE)[:20]))
