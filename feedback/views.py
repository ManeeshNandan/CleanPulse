from .issues import choices
from .models import Issue
from .access import rank, unit, local_users
from .models import WorkerStatus, Supply, CleaningAudit, AuditPlan
from .notifications import notify
from .models import Alert
import csv, io, uuid
from datetime import timedelta
import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.functions import Coalesce
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Location, Rating, Request, Event, Shift
from django.db.models import F
from django.contrib.auth import get_user_model
from django import forms
from .dispatch import escalate, roster, workers
from .languages import strings


def role(user):
    return "staff" if rank(user) == "Staff" else "manager"


def scoped(request, model):
    paths = {
        Location: "hospital",
        Request: "rating__location__hospital",
        Rating: "location__hospital",
        Shift: "location__hospital",
        Alert: "event__request__rating__location__hospital",
    }
    return model.objects.filter(
        **{paths.get(model, "request__rating__location__hospital"): unit(request)}
    )


def manager(user):
    if role(user) != "manager":
        raise PermissionDenied


from django.views.decorators.cache import never_cache
from .models import FormTraffic
from django.db.models import Sum


@login_required
@require_POST
def feedback_access(request, public_id):
    manager(request.user)
    place = get_object_or_404(scoped(request, Location), public_id=public_id, active=True)
    action = request.POST.get("action")
    if action not in ("pause", "resume"):
        return HttpResponseBadRequest()
    place.feedback_enabled = action == "resume"
    place.save(update_fields=["feedback_enabled"])
    messages.success(request, f"{place.name} · Feedback " + ("enabled" if place.feedback_enabled else "paused"))
    days = "30" if request.POST.get("days") == "30" else "7"
    return redirect(reverse("locations") + "?days=" + days + "#qr-" + str(public_id))


@never_cache
def rate(request, public_id):
    location = get_object_or_404(Location, public_id=public_id, active=True)
    def paused():
        return render(request, "feedback/paused.html", {"location": location}, status=403)

    if not location.feedback_enabled:
        return paused()
    if request.method == "GET" and "lang" not in request.GET:
        field = "qr" if request.GET.get("src") == "qr" else "direct"
        row, _ = FormTraffic.objects.get_or_create(location=location, day=timezone.localdate())
        FormTraffic.objects.filter(pk=row.pk).update(**{field: F(field) + 1})
    lang = request.GET.get("lang", "en")
    if lang not in strings:
        lang = "en"
    options = location.hospital.scale or [
        dict(face=f, label=strings[lang][k], score=i)
        for i, (f, k) in enumerate(
            [("😞", "poor"), ("😐", "average"), ("😊", "good")], 1
        )
    ]
    error = ""
    if request.method == "POST":
        try:
            data = signing.loads(
                request.POST.get("token", ""), salt="rating", max_age=3600
            )
            if data["location"] != str(public_id):
                raise ValueError
            submission_id = uuid.UUID(data["id"])
            index = int(request.POST.get("score", ""))
            if (
                not 1 <= index <= len(options)
                or data.get("scale") != location.hospital.scale
            ):
                raise ValueError
            selected = options[index - 1]
            score = selected["score"]
            kinds = set(request.POST.getlist("issue")) if score != 3 else set()
            if not kinds.issubset(Issue.Kind.values):
                raise ValueError
            comment = request.POST.get("comment", "").strip()
            if score not in (1, 2, 3) or len(comment) > 300:
                raise ValueError
        except (signing.BadSignature, ValueError, KeyError, TypeError):
            error = strings[lang]["error"]
        else:
            with transaction.atomic():
                if not Location.objects.select_for_update().filter(
                    pk=location.pk, active=True, feedback_enabled=True
                ).exists():
                    return paused()
                rating, created = Rating.objects.get_or_create(
                    submission_id=submission_id,
                    defaults={
                        "selected_face": selected["face"],
                        "selected_label": selected["label"],
                        "location": location,
                        "score": score,
                        "comment": comment,
                    },
                )
                if created and score != 3:
                    Issue.objects.bulk_create(
                        [Issue(rating=rating, kind=k) for k in kinds]
                    )
                    task = Request.objects.create(
                        rating=rating,
                        target=location.target,
                        assigned_to=roster(location) if score == 1 else None,
                        queue=(
                            Request.Queue.STAFF if score == 1 else Request.Queue.MANAGER
                        ),
                    )
                    notify(
                        Event.objects.create(request=task, action="Feedback received")
                    )
            return redirect(reverse("thanks", args=[public_id]) + "?lang=" + lang)
    token = signing.dumps(
        {
            "location": str(public_id),
            "id": str(uuid.uuid4()),
            "scale": location.hospital.scale,
        },
        salt="rating",
    )
    return render(
        request,
        "feedback/rate.html",
        {
            "location": location,
            "token": token,
            "options": options,
            "reasons": choices(lang),
            "error": error,
            "t": strings[lang],
            "lang": lang,
        },
    )


def thanks(request, public_id):
    location = get_object_or_404(Location, public_id=public_id, active=True)
    return render(
        request,
        "feedback/thanks.html",
        {
            "location": location,
            "t": strings.get(request.GET.get("lang"), strings["en"]),
        },
    )


@login_required
def dashboard(request):
    current_role = role(request.user)
    now = timezone.now()
    escalate(now)
    tasks = (
        scoped(request, Request)
        .annotate(deadline=Coalesce("reopened_at", "created_at") + F("target"))
        .select_related("rating__location", "assigned_to")
    )
    if current_role == "staff":
        tasks = tasks.filter(queue="staff")
    metrics = {
        "new": tasks.filter(status="new").count(),
        "active": tasks.filter(status="active").count(),
        "done": tasks.filter(
            status="done", resolved_at__date=timezone.localdate()
        ).count(),
        "overdue": tasks.exclude(status="done")
        .filter(escalated_at__isnull=False)
        .count(),
    }
    workload = [
        {"label": label, "count": tasks.filter(status=key).count(), "tone": tone}
        for key, label, tone in [
            ("new", "New", "red"),
            ("active", "In progress", "amber"),
            ("done", "Resolved", "green"),
        ]
    ]
    workload_total = sum(item["count"] for item in workload)
    for item in workload:
        item["pct"] = (
            round(100 * item["count"] / workload_total) if workload_total else 0
        )
    staff_locations = (
        tasks.exclude(status="done")
        .values("rating__location__name")
        .annotate(total=Count("id"))
        .order_by("-total")[:6]
    )
    rating_qs = scoped(request, Rating).filter(created_at__gte=now - timedelta(days=7))
    counts = {
        row["score"]: row["total"]
        for row in rating_qs.values("score").annotate(total=Count("id"))
    }
    total = sum(counts.values())
    mix = [
        {
            "label": label,
            "count": counts.get(score, 0),
            "pct": round(100 * counts.get(score, 0) / total) if total else 0,
            "tone": tone,
        }
        for score, label, tone in [
            (3, "Good", "green"),
            (2, "Average", "amber"),
            (1, "Poor", "red"),
        ]
    ]
    trend = []
    for days in range(6, -1, -1):
        day = timezone.localdate() - timedelta(days=days)
        daily = rating_qs.filter(created_at__date=day)
        trend.append(
            {
                "label": day.strftime("%a"),
                "good": daily.filter(score=3).count(),
                "average": daily.filter(score=2).count(),
                "poor": daily.filter(score=1).count(),
            }
        )
    maximum = max([r["good"] + r["average"] + r["poor"] for r in trend] + [1])
    for row in trend:
        for key in ("good", "average", "poor"):
            row[key + "_h"] = round(100 * row[key] / maximum)
    hotspots = (
        scoped(request, Location)
        .annotate(
            poor=Count(
                "ratings",
                filter=Q(
                    ratings__score=1, ratings__created_at__gte=now - timedelta(days=7)
                ),
            ),
            average=Count(
                "ratings",
                filter=Q(
                    ratings__score=2, ratings__created_at__gte=now - timedelta(days=7)
                ),
            ),
        )
        .filter(Q(poor__gt=0) | Q(average__gt=0))
        .order_by("-poor", "-average")[:6]
    )
    status = request.GET.get("status", "open")
    queue = request.GET.get("queue", "all")
    loc = request.GET.get("location", "")
    filtered = tasks
    issue = request.GET.get("issue", "")
    if issue in Issue.Kind.values:
        filtered = filtered.filter(rating__issues__kind=issue)
    else:
        issue = ""
    if request.GET.get("ticket"):
        try:
            filtered = filtered.filter(public_id=uuid.UUID(request.GET["ticket"]))
        except ValueError:
            return HttpResponseBadRequest("Invalid reference")
    if status == "late":
        filtered = filtered.filter(escalated_at__isnull=False).exclude(status="done")
    elif status == "mine":
        filtered = filtered.filter(assigned_to=request.user).exclude(status="done")
    elif status == "open":
        filtered = filtered.exclude(status="done")
    elif status in Request.Status.values:
        filtered = filtered.filter(status=status)
    elif status != "all":
        status = "open"
        filtered = filtered.exclude(status="done")
    if queue in Request.Queue.values and current_role == "manager":
        filtered = filtered.filter(queue=queue)
    if loc.isdigit():
        filtered = filtered.filter(rating__location_id=int(loc))
    from django.core.paginator import Paginator
    from django.db.models import Prefetch
    from .models import Evidence

    filtered = filtered.prefetch_related(
        Prefetch("photos", queryset=Evidence.objects.defer("image"))
    )
    page = Paginator(
        filtered.order_by("deadline", "id").prefetch_related(
            "events__actor", "rating__issues"
        ),
        15,
    ).get_page(request.GET.get("page"))
    heat = []
    if current_role == "manager":
        for site in (
            scoped(request, Location)
            .annotate(
                n=Count(
                    "ratings",
                    filter=Q(ratings__created_at__gte=now - timedelta(days=7)),
                ),
                good=Count(
                    "ratings",
                    filter=Q(
                        ratings__created_at__gte=now - timedelta(days=7),
                        ratings__score=3,
                    ),
                ),
            )
            .filter(n__gt=0)
        ):
            heat.append((site, round(100 * site.good / site.n)))
        heat.sort(key=lambda item: item[1])
    return render(
        request,
        "feedback/dashboard.html",
        {
            "heat": heat,
            "audits_due": AuditPlan.objects.filter(location__hospital=unit(request),
                location__active=True, active=True, due__lte=timezone.localdate()).count()
                if current_role=="manager" else 0,
            "late_audits": CleaningAudit.objects.filter(
                Q(owner=request.user) if current_role == "staff" else Q(),
                location__hospital=unit(request), state__in=["open","review"], due_at__lt=now).count(),
            "stock_alerts": Supply.objects.filter(hospital=unit(request)).filter(Q(balance__lte=F("threshold")) | Q(pending__gt=0)).count(),
            "pending_checks": (
                tasks.filter(status="done", queue="staff", verified_at=None).count()
                if current_role == "manager"
                else 0
            ),
            "unread": inbox(request).filter(read_at=None).count(),
            "workers": (
                local_users(workers(), unit(request))
                if current_role == "manager"
                else []
            ),
            "role": current_role,
            "metrics": metrics,
            "workload": workload,
            "workload_total": workload_total,
            "staff_locations": staff_locations,
            "mix": mix,
            "trend": trend,
            "total": total,
            "satisfaction": round(counts.get(3, 0) * 100 / total) if total else None,
            "hotspots": hotspots,
            "page": page,
            "status": status,
            "queue": queue,
            "selected_location": loc,
            "issue": issue,
            "issue_options": Issue.Kind.choices,
            "locations": scoped(request, Location).all(),
            "now": now,
            "overdue_before": now - timedelta(minutes=30),
        },
    )


@login_required
@require_POST
def action(request, public_id):
    current_role = role(request.user)
    escalate(timezone.now())
    operation = request.POST.get("operation")
    note = request.POST.get("note", "").strip()
    if len(note) > 300:
        return HttpResponseBadRequest("Note too long.")
    with transaction.atomic():
        task = get_object_or_404(
            scoped(request, Request).select_for_update(), public_id=public_id
        )
        if current_role == "staff" and task.queue != "staff":
            raise PermissionDenied
        if request.POST.get("cycle", "1") != str(task.cycle):
            return HttpResponse(
                "This visit has changed. Refresh the dashboard.", status=409
            )
        if task.status == "done":
            return HttpResponseBadRequest("Already resolved.")
        if (
            operation == "assign"
            and current_role == "manager"
            and task.queue == "staff"
            and task.status == "new"
        ):
            worker = request.POST.get("worker", "")
            if worker and not worker.isdigit():
                return HttpResponseBadRequest()
            task.assigned_to = (
                get_object_or_404(local_users(workers(), unit(request)), pk=worker)
                if worker
                else None
            )
            task.waiting_since = timezone.now()
            event = "Assigned" if worker else "Returned to shared queue"
            note = str(task.assigned_to) if worker else ""
        elif operation == "start" and task.status == "new":
            if task.assigned_to_id and task.assigned_to_id != request.user.id:
                raise PermissionDenied
            if task.queue == "staff":
                task.require_photos = Location.objects.select_for_update().get(
                    pk=task.rating.location_id).require_photos
            task.status = "active"
            task.started_at = timezone.now()
            task.assigned_to = request.user
            event = "Started work"
        elif operation == "resolve" and task.status == "active":
            if current_role == "staff" and task.assigned_to_id != request.user.id:
                raise PermissionDenied
            if task.queue == "staff":
                tasks = (
                    Location.objects.select_for_update()
                    .get(pk=task.rating.location_id)
                    .checklist
                )
                if request.POST.getlist("checked") != tasks:
                    return HttpResponse(
                        "Checklist incomplete or changed. Refresh and confirm each task.",
                        status=409,
                    )
                task.completed_tasks = tasks
            task.status = "done"
            task.resolved_at = timezone.now()
            event = "Resolved"
        elif (
            operation == "delegate"
            and current_role == "manager"
            and task.queue == "manager"
        ):
            task.queue = "staff"
            task.status = "new"
            task.assigned_to = roster(task.rating.location)
            task.started_at = None
            task.waiting_since = timezone.now()
            event = "Routed to housekeeping"
        else:
            return HttpResponseBadRequest("Invalid transition.")
        if (operation in ("start", "resolve") and task.require_photos
                and not request.FILES.get("photo")):
            stage = "before" if operation == "start" else "after"
            messages.error(request, f"Attach the {stage} photo. Status unchanged.")
            return redirect("dashboard")
        if (
            request.FILES.get("photo")
            and operation in ("start", "resolve")
            and task.queue == "staff"
        ):
            try:
                image = cleaned_image(request.FILES["photo"])
            except ValueError:
                messages.error(
                    request,
                    "Choose a JPG, PNG or WebP photo up to 5 MB and 25 megapixels. Status unchanged.",
                )
                return redirect("dashboard")
            task.photos.create(
                cycle=task.cycle,
                stage="before" if operation == "start" else "after",
                image=image,
            )
        task.save()
        notify(
            Event.objects.create(
                request=task, actor=request.user, action=event, note=note
            )
        )
    messages.success(request, event + " — " + task.reference)
    return redirect("dashboard")


def csv_safe(value):
    value = str(value if value is not None else "")
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@"))
        or value.startswith(("\t", "\r", "\n"))
        else value
    )


@login_required
def locations(request):
    manager(request.user)
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        building = request.POST.get("building", "").strip()
        floor = request.POST.get("floor", "").strip()
        if not name or len(name) > 100 or len(building) > 100 or len(floor) > 60:
            messages.error(request, "Enter a valid location name, building and floor.")
        else:
            Location.objects.create(
                hospital=unit(request), name=name, building=building, floor=floor
            )
            messages.success(
                request, "Location created. Its QR code is ready to print."
            )
        return redirect("locations")
    days = 30 if request.GET.get("days") == "30" else 7
    since = timezone.localdate() - timedelta(days=days-1)
    traffic = {r["location_id"]: r for r in FormTraffic.objects.filter(
        location__hospital=unit(request), day__gte=since
    ).values("location_id").annotate(qr_count=Sum("qr"), direct_count=Sum("direct"))}
    places = list(scoped(request, Location).annotate(
        responses=Count("ratings"),
        recent=Count("ratings", filter=Q(ratings__created_at__date__gte=since))))
    for place in places:
        place.traffic = traffic.get(place.pk, {})
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="qr-activity-{days}d.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(["Hospital", "Location", "Building", "Floor", "Status",
                         "From", "Through", "QR opens", "Direct opens", "Submissions", "Form URL"])
        for place in places:
            state = "Inactive" if not place.active else ("Active" if place.feedback_enabled else "Paused")
            writer.writerow(map(csv_safe, [
                unit(request).name, place.name, place.building, place.floor, state,
                since, timezone.localdate(), place.traffic.get("qr_count", 0),
                place.traffic.get("direct_count", 0), place.recent, public_url(place)]))
        return response
    if request.GET.get("format") == "posters":
        printable = [p for p in places if p.active and p.feedback_enabled]
        for place in printable:
            place.public_url = public_url(place)
            place.hospital = unit(request)
        return render(request, "feedback/posters.html", {"printable": printable})
    return render(
        request,
        "feedback/locations.html",
        {
            "workers": local_users(workers(), unit(request)),
            "shifts": scoped(request, Shift)
            .filter(end__gt=timezone.now())
            .select_related("worker", "location"),
            "role": "manager",
            "locations": places, "days": days,
        },
    )


def public_url(location):
    return settings.PUBLIC_BASE_URL + reverse("rate", args=[location.public_id])


@login_required
def poster(request, public_id):
    manager(request.user)
    location = get_object_or_404(scoped(request, Location), public_id=public_id)
    return render(
        request,
        "feedback/poster.html",
        {"location": location, "public_url": public_url(location)},
    )


@login_required
def qr_image(request, public_id):
    manager(request.user)
    location = get_object_or_404(scoped(request, Location), public_id=public_id)
    image = qrcode.make(public_url(location) + "?src=qr")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return HttpResponse(buffer.getvalue(), content_type="image/png")


@login_required
def export(request):
    manager(request.user)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="cleanpulse-feedback.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "Location",
            "Building",
            "Floor",
            "Rating",
            "Reasons",
            "Selected label",
            "Smiley",
            "Comment",
            "Date",
            "Request",
            "Queue",
            "Status",
            "Assigned to",
            "Resolved at",
        ]
    )
    for rating in (
        scoped(request, Rating)
        .select_related("location", "service_request__assigned_to")
        .prefetch_related("issues")
        .iterator(chunk_size=500)
    ):
        task = getattr(rating, "service_request", None)
        writer.writerow(
            [
                csv_safe(rating.location.name),
                csv_safe(rating.location.building),
                csv_safe(rating.location.floor),
                rating.get_score_display(),
                " | ".join(i.get_kind_display() for i in rating.issues.all()),
                csv_safe(rating.selected_label),
                csv_safe(rating.selected_face),
                csv_safe(rating.comment),
                timezone.localtime(rating.created_at).isoformat(),
                task.reference if task else "",
                task.get_queue_display() if task else "",
                task.get_status_display() if task else "",
                csv_safe(task.assigned_to.username if task and task.assigned_to else ""),
                (
                    timezone.localtime(task.resolved_at).isoformat()
                    if task and task.resolved_at
                    else ""
                ),
            ]
        )
    return response


class Coverage(forms.Form):
    start = forms.DateTimeField()
    end = forms.DateTimeField()
    worker = forms.ModelChoiceField(queryset=workers())


@login_required
@require_POST
@transaction.atomic
def configure(request, public_id):
    manager(request.user)
    site = get_object_or_404(
        scoped(request, Location).select_for_update(), public_id=public_id
    )
    if "photo_policy" in request.POST:
        if request.POST["photo_policy"] not in ("required", "optional"):
            return HttpResponseBadRequest()
        site.require_photos = request.POST["photo_policy"] == "required"
        site.save(update_fields=["require_photos"])
        messages.success(request, "Photo policy saved for future starts at " + site.name)
    elif "checklist" in request.POST:
        items = [
            line.strip()
            for line in request.POST["checklist"].splitlines()
            if line.strip()
        ]
        if (
            len(items) > 12
            or any(len(t) > 100 or "\x00" in t for t in items)
            or len(set(t.casefold() for t in items)) != len(items)
        ):
            messages.error(
                request, "Use up to 12 distinct tasks, each up to 100 characters."
            )
        else:
            site.checklist = items
            site.save(update_fields=["checklist"])
            messages.success(request, "Cleaning checklist saved for " + site.name)
    elif "minutes" in request.POST:
        value = request.POST["minutes"]
        if not value.isdecimal() or len(value) > 4 or not 1 <= int(value) <= 1440:
            messages.error(request, "Enter a target from 1 to 1440 minutes.")
        else:
            site.target = timedelta(minutes=int(value))
            site.save(update_fields=["target"])
            messages.success(request, "Target saved for future requests.")
    elif "remove" in request.POST:
        get_object_or_404(Shift, location=site, pk=request.POST["remove"]).delete()
        messages.success(
            request, "Coverage removed. Existing assignments are unchanged."
        )
    else:
        form = Coverage(request.POST)
        form.fields["worker"].queryset = local_users(workers(), unit(request))
        if form.is_valid():
            data = form.cleaned_data
            if (
                data["end"] > max(data["start"], timezone.now())
                and not site.shifts.filter(
                    start__lt=data["end"], end__gt=data["start"]
                ).exists()
            ):
                Shift.objects.create(location=site, **data)
                messages.success(request, "Coverage scheduled.")
                return redirect("locations")
        messages.error(
            request,
            "Choose an active staff member and a valid shift without overlapping coverage.",
        )
    return redirect("locations")


def cleaned_image(upload):
    from PIL import Image, ImageOps, UnidentifiedImageError

    if upload.size > 5 * 1024 * 1024:
        raise ValueError
    try:
        with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 25000000:
                raise ValueError
            image.thumbnail((1280, 1280))
            result = ImageOps.exif_transpose(image).convert("RGB")
            result.info.clear()
            output = io.BytesIO()
            result.save(output, "JPEG", quality=82)
            return output.getvalue()
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError from exc


@login_required
def photo(request, public_id, stage):
    from .models import Evidence

    task = get_object_or_404(scoped(request, Request), public_id=public_id)
    if role(request.user) != "manager" and (
        task.queue != "staff" or task.assigned_to_id != request.user.pk
    ):
        raise PermissionDenied
    cycle = request.GET.get("cycle", str(task.cycle))
    if not cycle.isascii() or not cycle.isdigit() or len(cycle) > 9:
        return HttpResponseBadRequest()
    if int(cycle) != task.cycle and role(request.user) != "manager":
        raise PermissionDenied
    response = HttpResponse(
        get_object_or_404(Evidence, request=task, stage=stage, cycle=int(cycle)).image,
        content_type="image/jpeg",
    )
    response["Cache-Control"] = "private, no-store"
    return response


def inbox(request):
    rows = scoped(request, Alert).filter(recipient=request.user)
    if role(request.user) == "staff":
        rows = rows.filter(management=False, event__request__queue="staff")
    return rows


@login_required
def alerts(request):
    from django.core.paginator import Paginator

    current = role(request.user)
    mine = inbox(request)
    tab = request.GET.get("tab", "unread")
    rows = mine
    if tab == "mail":
        manager(request.user)
        rows = scoped(request, Alert).exclude(state="disabled")
        if request.GET.get("state"):
            rows = rows.filter(state=request.GET["state"])
    elif tab == "unread":
        rows = mine.filter(read_at=None)
    else:
        tab = "all"
    if request.method == "POST":
        if tab == "mail":
            if settings.ALERT_EMAIL:
                rows.filter(
                    pk=request.POST.get("retry"), state__in=["failed", "no address"]
                ).update(state="queued", next_try=timezone.now(), attempts=0, error="")
            return redirect(reverse("alerts") + "?tab=mail")
        if request.POST.get("read") == "all":
            mine.filter(read_at=None).update(read_at=timezone.now())
            return redirect("alerts")
        item = get_object_or_404(mine, pk=request.POST.get("read"))
        if not item.read_at:
            item.read_at = timezone.now()
            item.save(update_fields=["read_at"])
        return redirect(
            reverse("dashboard")
            + "?status=all&ticket="
            + str(item.event.request.public_id)
            + "#requests"
        )
    page = Paginator(
        rows.select_related("event__request__rating__location", "recipient"), 20
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "feedback/alerts.html",
        dict(
            role=current,
            tab=tab,
            page=page,
            enabled=settings.ALERT_EMAIL,
            worker=WorkerStatus.objects.first() if tab == "mail" else None,
            cutoff=timezone.now() - timedelta(minutes=3),
            mailcounts=(
                scoped(request, Alert).aggregate(
                    queued=Count("id", filter=Q(state="queued")),
                    failed=Count(
                        "id", filter=Q(state__in=["failed", "uncertain", "no address"])
                    ),
                    accepted=Count("id", filter=Q(state="accepted")),
                )
                if tab == "mail"
                else {}
            ),
            state=request.GET.get("state", ""),
            states=[
                "queued",
                "sending",
                "accepted",
                "failed",
                "uncertain",
                "skipped",
                "no address",
            ],
            unread=mine.filter(read_at=None).count(),
        ),
    )


@login_required
def quality(request):
    from django.core.paginator import Paginator
    from django.db.models import Prefetch
    from .models import Inspection, Evidence

    manager(request.user)
    tab = request.GET.get("tab", "pending")
    if tab not in ("pending", "verified", "returned"):
        tab = "pending"
    pending = scoped(request, Request).filter(
        queue="staff", status="done", verified_at=None
    )
    history = scoped(request, Inspection).all()
    place = request.GET.get("place", "")
    if place.isascii() and place.isdigit() and len(place) < 12:
        pending = pending.filter(rating__location_id=place)
        history = history.filter(request__rating__location_id=place)
    photos = Prefetch(
        "photos", queryset=Evidence.objects.defer("image").order_by("-stage")
    )
    if tab == "pending":
        rows = (
            pending.select_related("rating__location", "assigned_to")
            .prefetch_related(photos, "events", "rating__issues")
            .order_by("resolved_at", "id")
        )
        if request.GET.get("ticket"):
            try:
                rows = rows.filter(public_id=uuid.UUID(request.GET["ticket"]))
            except ValueError:
                return HttpResponseBadRequest()
    else:
        rows = (
            history.filter(passed=tab == "verified")
            .select_related("request__rating__location", "reviewer")
            .prefetch_related(
                Prefetch(
                    "request__photos",
                    queryset=Evidence.objects.defer("image").order_by("-stage"),
                )
            )
        )
    page = Paginator(rows, 10).get_page(request.GET.get("page"))
    for row in page:
        task = row if tab == "pending" else row.request
        row.pictures = [p for p in task.photos.all() if p.cycle == row.cycle]
        if tab == "pending":
            last = next((e for e in task.events.all() if e.action == "Resolved"), None)
            row.resolution = last.note if last else ""
    return render(
        request,
        "feedback/quality.html",
        dict(
            role="manager",
            page=page,
            tab=tab,
            place=place,
            locations=scoped(request, Location).all(),
            pending=pending.count(),
            passed=history.filter(passed=True).count(),
            returned=history.filter(passed=False).count(),
        ),
    )


@login_required
@require_POST
@transaction.atomic
def inspect_work(request, public_id):
    from .models import Inspection

    manager(request.user)
    task = get_object_or_404(
        scoped(request, Request).select_for_update(), public_id=public_id, queue="staff"
    )
    if (
        task.status != "done"
        or task.verified_at
        or str(task.cycle) != request.POST.get("cycle")
    ):
        return HttpResponse("This visit is no longer awaiting inspection.", status=409)
    decision = request.POST.get("decision")
    note = request.POST.get("note", "").strip()
    if (
        decision not in ("verify", "return")
        or len(note) > 300
        or (decision == "return" and not note)
    ):
        messages.error(
            request, "Enter a reason of up to 300 characters for repeat cleaning."
        )
        return redirect(reverse("quality") + "?ticket=" + str(public_id))
    passed = decision == "verify"
    if passed and task.require_photos:
        stages = set(task.photos.filter(cycle=task.cycle).values_list("stage", flat=True))
        if stages != {"before", "after"} or request.POST.get("compared") != "yes":
            messages.error(request, "Compare both visit photos and confirm before verifying.")
            return redirect(reverse("quality") + "?ticket=" + str(public_id))
    Inspection.objects.create(
        require_photos=task.require_photos,
        completed_tasks=task.completed_tasks,
        request=task,
        reviewer=request.user,
        cycle=task.cycle,
        worker=task.assigned_to.username if task.assigned_to else "",
        started_at=task.started_at,
        completed=task.resolved_at,
        deadline=task.due_at,
        escalated_at=task.escalated_at,
        passed=passed,
        note=note,
    )
    if passed:
        task.verified_at = timezone.now()
        action = "Cleaning verified"
    else:
        task.completed_tasks = []
        task.reassigned_at = task.waiting_since = None
        task.escalation_level = 0
        task.require_photos = False
        task.cycle += 1
        task.status = "new"
        task.started_at = task.resolved_at = task.escalated_at = None
        task.reopened_at = timezone.now()
        task.target = task.rating.location.target
        task.assigned_to = roster(task.rating.location)
        action = "Repeat cleaning requested"
    task.save()
    event = Event.objects.create(
        request=task, actor=request.user, action=action, note=note
    )
    if not passed:
        notify(event)
    messages.success(request, action + " · " + task.reference)
    return redirect("quality")


@login_required
def performance(request):
    from .models import Inspection
    from collections import defaultdict
    from datetime import timedelta

    manager(request.user)
    days = 30 if request.GET.get("days") == "30" else 7
    now = timezone.now()
    start = now - timedelta(days=days)
    stats = defaultdict(lambda: dict(total=0, met=0, minutes=0))

    def add(site, completed, deadline, origin):
        row = stats[site]
        row["total"] += 1
        row["met"] += int(completed <= deadline)
        row["minutes"] += max(0, (completed - origin).total_seconds() / 60)

    for t in (
        scoped(request, Request)
        .filter(queue="staff", status="done", resolved_at__range=(start, now))
        .select_related("rating__location")
    ):
        add(t.rating.location, t.resolved_at, t.due_at, t.reopened_at or t.created_at)
    # Returned visits were replaced on the request. Recover their original start
    # from the previous return event or original creation.
    for check in (
        scoped(request, Inspection)
        .filter(passed=False, completed__range=(start, now))
        .select_related("request__rating__location")
        .prefetch_related("request__checks")
    ):
        previous = next(
            (v for v in check.request.checks.all() if v.cycle == check.cycle - 1), None
        )
        add(
            check.request.rating.location,
            check.completed,
            check.deadline,
            previous.checked if previous else check.request.created_at,
        )
    rows = []
    for site, row in stats.items():
        rows.append(
            dict(
                site=site,
                **row,
                percent=round(100 * row["met"] / row["total"]),
                avg=round(row["minutes"] / row["total"], 1)
            )
        )
    rows.sort(key=lambda r: (r["percent"], str(r["site"])))
    total = sum(r["total"] for r in rows)
    met = sum(r["met"] for r in rows)
    return render(
        request,
        "feedback/performance.html",
        dict(
            role="manager", rows=rows, days=days, total=total, met=met, late=total - met
        ),
    )
