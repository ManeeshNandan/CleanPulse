import csv
from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from .access import rank, unit
from .models import Inspection, Request, CleaningRound, Location
from .rounds import safe


def summary(name):
    return dict(
        name=name, first=0, passed=0, reviewed=0, repeats=0, waiting=0, oldest=None
    )


@login_required
def outcomes(request):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    hospital = unit(request)
    days = (
        int(request.GET.get("days"))
        if request.GET.get("days") in ("7", "14", "28")
        else 14
    )
    kind = request.GET.get("kind", "all")
    if kind not in ("requests", "rounds"):
        kind = "all"
    now = timezone.now()
    start = now - timedelta(days=days)
    sites = {p.pk: summary(str(p)) for p in Location.objects.filter(hospital=hospital)}
    total = summary("Hospital total")

    def add(site, completed, first, passed):
        if site not in sites:
            return
        for row in (sites[site], total):
            if passed is None:
                row["waiting"] += 1
                if completed:
                    row["oldest"] = max(
                        row["oldest"] or 0, int((now - completed).total_seconds() // 60)
                    )
            else:
                row["reviewed"] += 1
                row["repeats"] += int(not passed)
                row["first"] += int(first)
                row["passed"] += int(first and passed)

    if kind != "rounds":
        for site, cycle, passed in Inspection.objects.filter(
            request__rating__location__hospital=hospital, completed__range=(start, now)
        ).values_list("request__rating__location_id", "cycle", "passed"):
            add(site, None, cycle == 1, passed)
        for site, t in Request.objects.filter(
            rating__location__hospital=hospital,
            queue="staff",
            status="done",
            verified_at=None,
        ).values_list("rating__location_id", "resolved_at"):
            add(site, t, False, None)
    if kind != "requests":
        from django.db.models import Q

        visits = CleaningRound.objects.filter(
            location__hospital=hospital, completed__isnull=False, cancelled=None
        ).filter(Q(reviewed=None) | Q(completed__range=(start, now)))
        for site, t, original, reviewed, repeat in visits.values_list(
            "location_id", "completed", "original_id", "reviewed", "repeat_required"
        ):
            add(site, t, original is None, not repeat if reviewed else None)
    rows = sorted(
        [r for r in sites.values() if r["waiting"] or r["reviewed"]],
        key=lambda r: (-r["waiting"], -r["repeats"], r["name"]),
    )
    for row in [total] + rows:
        row["rate"] = (
            round(100 * row["passed"] / row["first"], 1) if row["first"] else None
        )
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            'attachment; filename="inspection-outcomes.csv"'
        )
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(
            [
                "Location",
                "Visit type",
                "From",
                "As of",
                "Reviewed",
                "First visits reviewed",
                "First visits passed",
                "First pass %",
                "Repeat decisions",
                "Waiting now",
                "Oldest wait (min)",
            ]
        )
        for r in [total] + rows:
            writer.writerow(
                [
                    safe(r["name"]),
                    kind,
                    start.isoformat(),
                    now.isoformat(),
                    r["reviewed"],
                    r["first"],
                    r["passed"],
                    r["rate"],
                    r["repeats"],
                    r["waiting"],
                    r["oldest"],
                ]
            )
        return response
    return render(
        request,
        "feedback/outcomes.html",
        dict(
            role="manager",
            days=days,
            periods=[7, 14, 28],
            kind=kind,
            total=total,
            rows=rows,
        ),
    )
