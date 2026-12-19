import csv, uuid
from datetime import datetime, timedelta, date, time
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction, IntegrityError
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from .access import rank, unit, local_users
from .dispatch import workers
from .notifications import staff
from .models import Location, CleaningRound, RoundTransfer
from django.db.models import OuterRef, Subquery, F
from django.http import JsonResponse
from django.views.decorators.cache import never_cache


class Plan(forms.Form):
    location = forms.ModelChoiceField(queryset=Location.objects.none())
    assigned = forms.ModelChoiceField(
        queryset=workers().none(), required=False, empty_label="Shared staff queue"
    )
    start = forms.DateField(
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
    )
    end = forms.DateField(
        label="Through (inclusive)",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    clock = forms.TimeField(
        label="Start time", widget=forms.TimeInput(attrs={"type": "time"})
    )
    minutes = forms.IntegerField(
        min_value=5, max_value=240, initial=30, label="Window in minutes"
    )
    days = forms.MultipleChoiceField(
        choices=list(enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])),
        initial=list(range(7)),
        widget=forms.CheckboxSelectMultiple,
    )
    instructions = forms.CharField(required=False, max_length=200)

    def __init__(self, hospital, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["location"].queryset = Location.objects.filter(
            hospital=hospital, active=True
        )
        self.fields["assigned"].queryset = local_users(workers(), hospital)

    def clean(self):
        values = super().clean()
        if self.errors:
            return values
        length = (values["end"] - values["start"]).days + 1
        if (
            not 1 <= length <= 90
            or values["start"] < timezone.localdate()
            or values["end"] > timezone.localdate() + timedelta(days=365)
        ):
            raise forms.ValidationError("Choose 1–90 days within the next year.")
        self.times = []
        for offset in range(length):
            day = values["start"] + timedelta(days=offset)
            if str(day.weekday()) in values["days"]:
                stamp = timezone.make_aware(datetime.combine(day, values["clock"]))
                if stamp > timezone.now():
                    self.times.append(stamp)
        if not self.times:
            raise forms.ValidationError(
                "No future visits match these dates, days and time."
            )
        return values


def visible(request):
    return CleaningRound.objects.filter(location__hospital=unit(request))


def safe(value):
    value = str(value)
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@"))
        or value.startswith(("\t", "\n", "\r"))
        else value
    )


def outstanding(request, now):
    latest = RoundTransfer.objects.filter(visit_id=OuterRef("pk")).order_by("-pk")
    qs = visible(request).filter(
        cancelled=None, completed=None, due__gte=now-timedelta(hours=24),
        assigned__isnull=False,
    ).annotate(
        last_recipient=Subquery(latest.values("recipient_id")[:1]),
        transferred=Subquery(latest.values("created")[:1]),
        receipt=Subquery(latest.values("acknowledged")[:1]),
    ).filter(last_recipient=F("assigned_id"), receipt=None)
    if rank(request.user) == "Staff":
        qs = qs.filter(assigned=request.user)
    return qs


@login_required
@never_cache
def transfer_count(request):
    now = timezone.now()
    pending = outstanding(request, now)
    cutoff = now - timedelta(minutes=unit(request).receipt_minutes)
    return JsonResponse(dict(count=pending.count(), overdue=pending.filter(transferred__lt=cutoff).count(),
                             hospital=unit(request).pk, user=request.user.pk))


@login_required
def rounds(request):
    hospital = unit(request)
    manages = rank(request.user) != "Staff"
    if request.method == "POST" and "receipt_minutes" in request.POST:
        if not manages:
            raise PermissionDenied
        value = request.POST["receipt_minutes"]
        if request.POST.get("hospital") != str(hospital.pk):
            return HttpResponse("Hospital changed. Refresh the page.", status=409)
        if not value.isascii() or not value.isdigit() or len(value)>4 or not 1 <= int(value) <= 1440:
            return HttpResponseBadRequest("Enter 1–1440 minutes.")
        hospital.receipt_minutes = int(value)
        hospital.save(update_fields=["receipt_minutes"])
        messages.success(request, "Transfer acknowledgement target updated.")
        return redirect("/rounds/?view=receipts")
    today = timezone.localdate()
    initial = {"start": today, "end": today + timedelta(days=6)}
    draft = False
    if manages and request.method == "GET" and "day" in request.GET:
        try:
            day = date.fromisoformat(request.GET["day"])
            hour = int(request.GET.get("hour", ""))
            if today < day <= today + timedelta(days=7) and hour in range(0, 24, 2):
                site = next(
                    (
                        p
                        for p in Location.objects.filter(hospital=hospital, active=True)
                        if str(p.public_id) == request.GET.get("site")
                    ),
                    None,
                )
                clock = time(hour)
                if hour and request.GET.get("early") == "1":
                    clock = time(hour - 1, 30)
                initial.update(start=day, end=day, clock=clock, location=site)
                draft = True
        except ValueError:
            pass
    form = Plan(
        hospital,
        request.POST if request.method == "POST" else None,
        initial=initial,
    )
    if request.method == "POST":
        if not manages:
            raise PermissionDenied
        if form.is_valid():
            v = form.cleaned_data
            batch = uuid.uuid4()
            try:
                with transaction.atomic():
                    location = Location.objects.select_for_update().get(
                        pk=v["location"].pk, hospital=hospital, active=True
                    )
                    CleaningRound.objects.bulk_create(
                        [
                            CleaningRound(
                                location=location,
                                batch=batch,
                                starts=stamp,
                                due=stamp + timedelta(minutes=v["minutes"]),
                                assigned=v["assigned"],
                                creator=request.user,
                                instructions=v["instructions"],
                            )
                            for stamp in form.times
                        ]
                    )
            except IntegrityError:
                form.add_error(
                    None,
                    "That location already has a visit at one of these start times. No visits were added.",
                )
            else:
                messages.success(request, f"{len(form.times)} visits scheduled.")
                return redirect("/rounds/?view=next")
    view = request.GET.get("view", "today")
    now = timezone.now()
    midnight = timezone.make_aware(datetime.combine(today, time.min))
    qs = visible(request).select_related(
        "location",
        "assigned",
        "cleaner",
        "creator",
        "cancelled_by",
        "reviewer",
        "repeat_visit",
    )
    pending = qs.filter(completed__isnull=False, reviewed=None, cancelled=None)
    waiting = outstanding(request, now)
    allowance = timedelta(minutes=hospital.receipt_minutes)
    overdue_receipts = waiting.filter(transferred__lt=now-allowance)
    if view in ("receipts", "unconfirmed"):
        chosen = overdue_receipts if view == "unconfirmed" else waiting
        qs = qs.filter(pk__in=chosen.values("pk"))
    elif view == "inspect":
        if not manages:
            raise PermissionDenied
        qs = pending.order_by("completed", "pk")
        if "visit" in request.GET:
            value = request.GET["visit"]
            if not value.isascii() or not value.isdigit() or len(value) > 18:
                return HttpResponseBadRequest()
            qs = qs.filter(pk=value)
    elif view == "next":
        qs = qs.filter(starts__gt=now, cancelled=None)
    elif view == "history":
        qs = qs.filter(
            starts__gte=midnight - timedelta(days=27), starts__lte=now
        ).order_by("-starts")
    elif view == "open":
        qs = qs.filter(
            starts__lte=now,
            due__gte=now - timedelta(hours=24),
            completed=None,
            cancelled=None,
        )
    else:
        view = "today"
        qs = qs.filter(starts__gte=midnight, starts__lt=midnight + timedelta(days=1))
    if request.GET.get("mine") == "1":
        qs = qs.filter(assigned=request.user)
    rows = list(qs.prefetch_related("transfers"))
    for r in rows:
        r.label = r.state(now)
        latest = next(iter(r.transfers.all()), None)
        if (latest and latest.recipient_id and latest.recipient_id == r.assigned_id
                and not latest.acknowledged and r.label in ("Upcoming", "Due now", "Overdue")):
            r.awaiting = latest
            r.receipt_due = latest.created + allowance
            r.receipt_late = now > r.receipt_due
            r.wait_minutes = max(0, int((now-latest.created).total_seconds()//60))
        r.can_transfer = manages and r.label in ("Upcoming", "Due now", "Overdue")
        r.can_finish = r.label in ("Due now", "Overdue") and (
            manages or r.assigned_id in (None, request.user.pk)
        )
    if view in ("receipts", "unconfirmed"):
        rows.sort(key=lambda r: getattr(r, "receipt_due", now))
    if request.GET.get("format") == "csv":
        if not manages:
            raise PermissionDenied
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="cleanpulse-rounds.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(
            [
                "Location",
                "Starts",
                "Due",
                "Assigned",
                "Status",
                "Completed",
                "Completed by",
                "Instructions",
                "Note",
                "Created by",
                "Cancelled by",
                "Cancelled at",
                "Confirmed tasks",
                "Visit ID",
                "Original visit",
                "Inspection",
                "Reviewed by",
                "Reviewed at",
                "Review note",
                "Repeat visit",
                "Transfer history", "Awaiting receipt", "Receipt due", "Waiting (min)", "Receipt overdue",
            ]
        )

        def ts(value):
            return timezone.localtime(value).isoformat() if value else ""

        for r in rows:
            writer.writerow(
                [
                    safe(r.location),
                    ts(r.starts),
                    ts(r.due),
                    safe(r.assigned or ""),
                    r.label,
                    ts(r.completed),
                    safe(r.cleaner or ""),
                    safe(r.instructions),
                    safe(r.note),
                    safe(r.creator or ""),
                    safe(r.cancelled_by or ""),
                    ts(r.cancelled),
                    safe(" | ".join(r.completed_tasks)),
                    r.pk,
                    r.original_id or "",
                    r.outcome,
                    safe(r.reviewer or ""),
                    ts(r.reviewed),
                    safe(r.review_note),
                    r.repeat_visit.pk if r.repeat_required else "",
                    safe(" | ".join(
                        f"{ts(x.created)} {x.manager}: {x.previous} → {x.incoming} ({x.reason})"
                        + (f" · Received {ts(x.acknowledged)}" if x.acknowledged else "")
                        for x in r.transfers.all()
                    )),
                    "Yes" if getattr(r, "awaiting", None) else "No",
                    ts(getattr(r, "receipt_due", None)),
                    getattr(r, "wait_minutes", ""),
                    getattr(r, "receipt_late", ""),
                ]
            )
        return response
    from django.core.paginator import Paginator

    def n(*labels):
        return sum(r.label in labels for r in rows)

    return render(
        request,
        "feedback/rounds.html",
        dict(
            form=form,
            workers=staff(hospital).order_by("username") if manages else [],
            draft=draft,
            view=view,
            mine=request.GET.get("mine") == "1",
            role="manager" if manages else "staff",
            zone=timezone.get_current_timezone_name(),
            page=Paginator(rows, 25).get_page(request.GET.get("page")),
            upcoming=n("Upcoming"),
            due=n("Due now"),
            late=n("Overdue", "Missed"),
            done=n("On time", "Late"),
            views=[
                ("today", "Today"),
                ("open", "Due & overdue"),
                ("next", "Upcoming"),
                ("receipts", f"Awaiting receipt ({waiting.count()})"),
                ("unconfirmed", f"Overdue receipts ({overdue_receipts.count()})"),
                ("history", "28-day history"),
                *(
                    [("inspect", f"Awaiting inspection ({pending.count()})")]
                    if manages
                    else []
                ),
            ],
        ),
    )


@login_required
@require_POST
@transaction.atomic
def update(request, pk):
    manages = rank(request.user) != "Staff"
    r = get_object_or_404(visible(request).select_for_update(), pk=pk)
    now = timezone.now()
    op = request.POST.get("action")
    if op == "acknowledge":
        if r.assigned_id != request.user.pk:
            raise PermissionDenied
        latest = r.transfers.first()
        if (not latest or latest.recipient_id != request.user.pk
                or str(latest.pk) != request.POST.get("transfer_id")
                or r.state(now) not in ("Upcoming", "Due now", "Overdue")
                or not r.transfers.filter(pk=latest.pk, acknowledged=None).update(acknowledged=now)):
            return HttpResponse("Transfer has changed or closed. Refresh the queue.", status=409)
        messages.success(request, f"Round #{pk} acknowledged. Cleaning remains pending.")
        return redirect("/rounds/?view=receipts")
    if op == "transfer":
        if not manages:
            raise PermissionDenied
        data = request.POST
        latest = r.transfers.values_list("pk", flat=True).first() or 0
        if (
            r.state(now) not in ("Upcoming", "Due now", "Overdue")
            or data.get("owner") != str(r.assigned_id or 0)
            or data.get("version") != str(latest)
            or data.get("hospital") != str(unit(request).pk)
        ):
            return HttpResponse("Visit changed or closed. Refresh before transferring.", status=409)
        reason = data.get("reason", "").strip()
        worker = data.get("worker", "")
        if not reason or len(reason) > 150 or "\x00" in reason:
            return HttpResponseBadRequest("Enter a reason of 1–150 characters.")
        if not worker.isascii() or not worker.isdigit() or len(worker) > 18:
            return HttpResponseBadRequest("Select an active staff member.")
        target = get_object_or_404(staff(unit(request)), pk=worker)
        if r.assigned_id == target.pk:
            return HttpResponseBadRequest("Choose a different staff member.")
        r.transfers.create(
            recipient=target,
            previous=str(r.assigned or "Shared queue"), incoming=target.username,
            manager=request.user.username, reason=reason,
        )
        r.assigned = target
        r.save(update_fields=["assigned"])
        messages.success(request, f"Round #{pk} assigned to {target}. Deadline unchanged.")
        if data.get("origin") == "handover":
            return redirect("/handover/#work")
        return redirect("/rounds/?view=next" if r.starts > now else "/rounds/?view=open")
    if op in ("approve", "repeat"):
        if not manages:
            raise PermissionDenied
        note = request.POST.get("review_note", "").strip()
        if not r.completed or r.cancelled or r.reviewed:
            return HttpResponse("Visit is not awaiting inspection.", status=409)
        if len(note) > 200 or (op == "repeat" and not note):
            messages.error(request, "Enter a repeat reason of up to 200 characters.")
            return redirect("/rounds/?view=inspect")
        updated = (
            visible(request)
            .filter(pk=pk, reviewed=None)
            .update(
                reviewed=now,
                reviewer=request.user,
                review_note=note,
                repeat_required=op == "repeat",
            )
        )
        if not updated:
            return HttpResponse("Visit already reviewed.", status=409)
        if op == "repeat":
            CleaningRound.objects.create(
                location=r.location,
                original=r,
                starts=now,
                due=now + (r.due - r.starts),
                instructions=note,
                creator=request.user,
            )
            messages.success(
                request, f"Repeat cleaning for visit #{pk} added to the shared queue."
            )
            return redirect("/rounds/?view=open")
        messages.success(request, f"Visit #{pk} approved.")
        return redirect("/rounds/?view=inspect")
    if op == "cancel":
        if not manages:
            raise PermissionDenied
        if r.state(now) != "Upcoming":
            return HttpResponse("Only future visits can be cancelled.", status=409)
        rows = visible(request).filter(
            batch=r.batch, starts__gte=r.starts, completed=None, cancelled=None
        )
        if request.POST.get("series") != "1":
            rows = rows.filter(pk=r.pk)
        count = rows.update(cancelled=now, cancelled_by=request.user)
        messages.success(request, f"{count} future visits cancelled.")
        return redirect("/rounds/?view=next")
    if op != "finish":
        return HttpResponseBadRequest()
    if not manages and r.assigned_id not in (None, request.user.pk):
        raise PermissionDenied
    if r.state(now) not in ("Due now", "Overdue"):
        return HttpResponse(
            "Visit is outside the completion window or already closed.", status=409
        )
    note = request.POST.get("note", "").strip()
    if len(note) > 200:
        return HttpResponseBadRequest()
    tasks = Location.objects.select_for_update().get(pk=r.location_id).checklist
    if request.POST.getlist("checked") != tasks:
        return HttpResponse(
            "Checklist incomplete or changed. Refresh and confirm each task.",
            status=409,
        )
    r.completed_tasks = tasks
    r.completed = now
    r.cleaner = request.user
    r.note = note
    r.save(update_fields=["completed", "cleaner", "note", "completed_tasks"])
    messages.success(request, "Round completed · " + r.location.name)
    return redirect("/rounds/?view=history")
