from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timedelta, time
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from .access import rank, unit
from django.core.exceptions import PermissionDenied
from .models import Location, Rating, Request, Inspection


def analyse(rows, visits, today):
    tomorrow = today + timedelta(days=1)
    buckets = [
        dict(label=f"{i:02}:00 – {i+2:02}:00", poor=0, total=0, similar=0)
        for i in range(0, 24, 2)
    ]
    dates = set()
    by_site = defaultdict(list)
    for site, stamp, score in rows:
        dt = timezone.localtime(stamp)
        by_site[site].append((stamp, score))
        if not today - timedelta(days=28) <= dt.date() < today:
            continue
        b = buckets[dt.hour // 2]
        b["total"] += 1
        b["poor"] += int(score == 1)
        if dt.weekday() == tomorrow.weekday():
            dates.add(dt.date())
            b["similar"] += int(score == 1)
    peak = max(b["poor"] for b in buckets)
    high = max(b["similar"] for b in buckets)
    for b in buckets:
        b["bar"] = round(100 * b["poor"] / (peak or 1))
        b["rate"] = round(100 * b["poor"] / b["total"]) if b["total"] else None
    forecast = None
    if len(dates) == 4 and sum(b["similar"] for b in buckets) >= 5:
        forecast = dict(
            slots=[b["label"] for b in buckets if b["similar"] == high],
            expected=high / 4,
        )
    times = defaultdict(list)
    for site, t in visits:
        times[site].append(t)
    pairs = before = after = 0
    window = timedelta(hours=2)
    for site, ends in times.items():
        ends.sort()
        points = sorted(by_site[site])
        stamps = [r[0] for r in points]
        for i, t in enumerate(ends):
            left = bisect_left(stamps, t) - 1
            right = bisect_right(stamps, t)
            if left < 0 or right == len(points):
                continue
            if t - stamps[left] > window or stamps[right] - t > window:
                continue
            if i and stamps[left] <= ends[i - 1]:
                continue
            if i + 1 < len(ends) and stamps[right] >= ends[i + 1]:
                continue
            if stamps[left] == stamps[right]:
                continue
            pairs += 1
            before += int(points[left][1] == 1)
            after += int(points[right][1] == 1)
    return dict(
        slots=buckets,
        forecast=forecast,
        tomorrow=tomorrow,
        peaks=[b["label"] for b in buckets if b["poor"] == peak and peak],
        peak=peak,
        pairs=pairs,
        before=before,
        after=after,
        change=round(100 * (after - before) / pairs, 1) if pairs else None,
        visits=len(visits),
    )


@login_required
def insights(request):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    places = Location.objects.filter(hospital=unit(request))
    selected = request.GET.get("site", "")
    targets = (
        places.filter(public_id=selected)
        if any(str(p.public_id) == selected for p in places)
        else places
    )
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today - timedelta(days=28), time.min))
    now = timezone.now()
    rows = Rating.objects.filter(
        location__in=targets, created_at__range=(start - timedelta(hours=2), now)
    ).values_list("location_id", "created_at", "score")
    interval = (start, now - timedelta(hours=2))
    visits = list(
        Request.objects.filter(
            rating__location__in=targets,
            queue="staff",
            status="done",
            resolved_at__range=interval,
        ).values_list("rating__location_id", "resolved_at")
    )
    visits.extend(
        Inspection.objects.filter(
            request__rating__location__in=targets,
            passed=False,
            completed__range=interval,
        ).values_list("request__rating__location_id", "completed")
    )
    return render(
        request,
        "feedback/insights.html",
        dict(
            role="manager",
            places=places,
            selected=selected,
            zone=timezone.get_current_timezone_name(),
            **analyse(rows, visits, today),
        ),
    )
