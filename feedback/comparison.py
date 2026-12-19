"""Compare feedback across hospitals or within the current hospital."""

import csv
from datetime import datetime, time, timedelta
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, Q
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from .access import unit, rank
from .models import Hospital, Location, Rating, Request


def percentages(row):
    row["share"] = round(100 * row["poor"] / row["total"], 1) if row["total"] else None
    row["delta"] = (
        round(100 * (row["poor"] / row["total"] - row["oldpoor"] / row["old"]), 1)
        if row["total"] and row["old"]
        else None
    )
    return row


def summary(group, site, days, now):
    end = timezone.make_aware(datetime.combine(timezone.localdate(now), time.min))
    start = end - timedelta(days=days)
    dimension = "location__hospital_id" if group else "location_id"
    places = (
        Hospital.objects.order_by("name")
        if group
        else Location.objects.filter(hospital=site)
    )
    ratings = Rating.objects.filter(
        created_at__gte=start - timedelta(days=days), created_at__lt=end
    )
    tasks = Request.objects.exclude(status="done")
    if not group:
        ratings = ratings.filter(location__hospital=site)
        tasks = tasks.filter(rating__location__hospital=site)
    recent = Q(created_at__gte=start)
    counts = ratings.values(dimension).annotate(
        total=Count("pk", filter=recent),
        poor=Count("pk", filter=recent & Q(score=1)),
        average=Count("pk", filter=recent & Q(score=2)),
        good=Count("pk", filter=recent & Q(score=3)),
        old=Count("pk", filter=~recent),
        oldpoor=Count("pk", filter=~recent & Q(score=1)),
    )
    by_id = {r[dimension]: r for r in counts}
    field = "rating__" + dimension
    active = (
        tasks.annotate(deadline=Coalesce("reopened_at", "created_at") + F("target"))
        .values(field)
        .annotate(open_count=Count("pk"), late=Count("pk", filter=Q(deadline__lte=now)))
    )
    pending = {r[field]: r for r in active}
    keys = "total poor average good old oldpoor open_count late".split()
    rows = []
    for place in places:
        row = dict.fromkeys(keys, 0)
        row.update(by_id.get(place.pk, {}))
        row.update(pending.get(place.pk, {}))
        rows.append(dict(name=str(place), pk=place.pk, **percentages(row)))
    rows.sort(key=lambda r: (-r["late"], -r["open_count"], r["name"]))
    totals = percentages({k: sum(row[k] for row in rows) for k in keys})
    return dict(
        periods=[7, 14, 28],
        rows=rows,
        totals=totals,
        start=start.date(),
        end=end.date() - timedelta(days=1),
        now=now,
        days=days,
        group=group,
        role="manager",
    )


@login_required
def comparison(request, group=False):
    if (group and not request.user.is_superuser) or rank(request.user) == "Staff":
        raise PermissionDenied
    value = request.GET.get("days", "7")
    days = int(value) if value in ("7", "14", "28") else 7
    report = summary(group, unit(request), days, timezone.now())
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="cleanpulse-{"hospitals" if group else "locations"}-{days}d.csv"'
        )
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(
            [
                "Hospital" if group else "Location",
                "Start",
                "End",
                "Ratings",
                "Poor",
                "Average",
                "Good",
                "Poor %",
                "Prior ratings",
                "Prior poor",
                "Change (pp)",
                "Open now",
                "Overdue now",
                "Snapshot",
            ]
        )
        for r in report["rows"]:
            name = r["name"]
            if name.lstrip().startswith(("=", "+", "-", "@")) or name.startswith(
                ("\t", "\r", "\n")
            ):
                name = "'" + name
            writer.writerow(
                [
                    name,
                    report["start"],
                    report["end"],
                    r["total"],
                    r["poor"],
                    r["average"],
                    r["good"],
                    r["share"],
                    r["old"],
                    r["oldpoor"],
                    r["delta"],
                    r["open_count"],
                    r["late"],
                    timezone.localtime(report["now"]).isoformat(),
                ]
            )
        return response
    if group:
        from .executive import executive
        executive(report, request.GET.get("slot"))
    return render(request, "feedback/comparison.html", report)
