from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timedelta, time
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from .access import rank, unit
from django.core.exceptions import PermissionDenied
from .models import Location, Rating, Request, Inspection, CleaningRound


def analyse(rows, visits, today, rounds=(), guards=()):
    tomorrow = today + timedelta(days=1)
    buckets = [
        dict(label=f"{i:02}:00 – {i+2:02}:00", poor=0, total=0, similar=0)
        for i in range(0, 24, 2)
    ]
    dates = [set() for _ in range(7)]
    counts = [[0] * 12 for _ in range(7)]
    by_site = defaultdict(list)
    for site, stamp, score in rows:
        dt = timezone.localtime(stamp)
        by_site[site].append((stamp, score))
        if not today - timedelta(days=28) <= dt.date() < today:
            continue
        b = buckets[dt.hour // 2]
        b["total"] += 1
        b["poor"] += int(score == 1)
        dates[dt.weekday()].add(dt.date())
        counts[dt.weekday()][dt.hour // 2] += int(score == 1)
    week = []
    for offset in range(1, 8):
        day = today + timedelta(days=offset)
        k = day.weekday()
        enough = len(dates[k]) == 4 and sum(counts[k]) >= 5
        top = max(counts[k])
        cells = [
            dict(
                hour=f"{2*i:02}",
                expected=n / 4 if enough else None,
                peak=enough and n == top,
                level=round(n * 4 / top) if enough else 0,
            )
            for i, n in enumerate(counts[k])
        ]
        week.append(
            dict(
                day=day,
                cells=cells,
                days=len(dates[k]),
                poor=sum(counts[k]),
                ready=enough,
            )
        )
    for i, b in enumerate(buckets):
        b["similar"] = counts[tomorrow.weekday()][i]
    peak = max(b["poor"] for b in buckets)
    high = max(b["similar"] for b in buckets)
    for b in buckets:
        b["bar"] = round(100 * b["poor"] / (peak or 1))
        b["rate"] = round(100 * b["poor"] / b["total"]) if b["total"] else None
    forecast = None
    if week[0]["ready"]:
        forecast = dict(
            slots=[b["label"] for b in buckets if b["similar"] == high],
            expected=high / 4,
        )
    times = defaultdict(list)
    details = []
    for kind, group in enumerate((visits, rounds, guards)):
        if kind < 2:
            details.append(
                dict(
                    name=["Complaint resolutions", "Scheduled rounds"][kind],
                    visits=len(group),
                    pairs=0,
                    before=0,
                    after=0,
                )
            )
        for site, t in group:
            times[site].append((t, kind))
    pairs = before = after = 0
    window = timedelta(hours=2)
    for site, ends in times.items():
        ends.sort()
        points = sorted(by_site[site])
        stamps = [r[0] for r in points]
        for i, (t, kind) in enumerate(ends):
            if kind == 2:
                continue
            left = bisect_left(stamps, t) - 1
            right = bisect_right(stamps, t)
            if left < 0 or right == len(points):
                continue
            if t - stamps[left] > window or stamps[right] - t > window:
                continue
            if i and stamps[left] <= ends[i - 1][0]:
                continue
            if i + 1 < len(ends) and stamps[right] >= ends[i + 1][0]:
                continue
            if stamps[left] == stamps[right]:
                continue
            details[kind]["pairs"] += 1
            details[kind]["before"] += int(points[left][1] == 1)
            details[kind]["after"] += int(points[right][1] == 1)
            pairs += 1
            before += int(points[left][1] == 1)
            after += int(points[right][1] == 1)
    for item in details:
        if item["pairs"]:
            item["change"] = round(
                100 * (item["after"] - item["before"]) / item["pairs"], 1
            )
    return dict(
        week=week,
        details=details,
        slots=buckets,
        forecast=forecast,
        tomorrow=tomorrow,
        peaks=[b["label"] for b in buckets if b["poor"] == peak and peak],
        peak=peak,
        pairs=pairs,
        before=before,
        after=after,
        change=round(100 * (after - before) / pairs, 1) if pairs else None,
        visits=len(visits) + len(rounds),
    )


def coverage(week, rows, targets, today):
    locations = {p.pk: p for p in targets if p.active}
    demand = defaultdict(lambda: defaultdict(int))
    for site, stamp, score in rows:
        if site not in locations or score != 1:
            continue
        dt = timezone.localtime(stamp)
        if today - timedelta(days=28) <= dt.date() < today:
            demand[dt.weekday(), dt.hour // 2][site] += 1
    start = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min))
    bookings = defaultdict(list)
    for visit in CleaningRound.objects.filter(
        location_id__in=locations,
        starts__gte=start,
        starts__lt=start + timedelta(days=7),
        cancelled=None,
        completed=None,
    ).select_related("assigned"):
        local = timezone.localtime(visit.starts)
        bookings[local.date(), local.hour // 2, visit.location_id].append(visit)
    groups = [[], [], []]
    for day in week:
        when = day["day"]
        for i, cell in enumerate(day["cells"]):
            if not cell["peak"]:
                continue
            for site, count in sorted(
                demand[when.weekday(), i].items(), key=lambda pair: (-pair[1], pair[0])
            ):
                visits = bookings[when, i, site]
                state = 2 if any(v.assigned_id for v in visits) else int(bool(visits))
                groups[state].append(
                    dict(
                        day=when,
                        hour=cell["hour"],
                        end=f"{2*i+2:02}",
                        place=locations[site],
                        count=count,
                        visits=visits,
                    )
                )
    return dict(
        gaps=groups[0],
        shared=groups[1],
        assigned=groups[2],
        booked=groups[1] + groups[2],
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
    interval = (start - timedelta(hours=2), now)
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
    scheduled = list(
        CleaningRound.objects.filter(
            location__in=targets, completed__range=interval, cancelled=None
        ).values_list("location_id", "completed")
    )
    cutoff = now - timedelta(hours=2)
    guards = []

    def eligible(group):
        included = []
        for site, t in group:
            (included if start <= t <= cutoff else guards).append((site, t))
        return included

    visits = eligible(visits)
    scheduled = eligible(scheduled)
    report = analyse(rows, visits, today, scheduled, guards)
    return render(
        request,
        "feedback/insights.html",
        dict(
            role="manager",
            places=places,
            selected=selected,
            zone=timezone.get_current_timezone_name(),
            coverage=coverage(report["week"], rows, targets, today),
            **report,
        ),
    )
