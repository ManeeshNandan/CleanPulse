from collections import defaultdict
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from .access import unit
from .models import CleaningRound, Location, Rating
from .reports import midnight
from .views import manager


def recommendations(hospital, today):
    observed = defaultdict(set)
    incidents = defaultdict(set)
    ratings = Rating.objects.filter(
        location__hospital=hospital, location__active=True,
        created_at__gte=midnight(today - timedelta(days=28)), created_at__lt=midnight(today))
    for site, stamp, score in ratings.values_list("location_id", "created_at", "score").iterator():
        local = timezone.localtime(stamp)
        key = (site, local.weekday())
        observed[key].add(local.date())
        if score == 1:
            incidents[key, local.hour // 2 * 2].add(local.date())

    rounds = defaultdict(list)
    visits = CleaningRound.objects.filter(location__hospital=hospital, cancelled=None,
        due__gt=midnight(today), starts__lt=midnight(today + timedelta(days=8)))
    for site, start, due in visits.values_list("location_id", "starts", "due"):
        rounds[site].append((start, due))

    rows = []
    quiet = []
    for site in Location.objects.filter(hospital=hospital, active=True).order_by("name"):
        found = False
        for offset in range(1, 8):
            day = today + timedelta(days=offset)
            key = (site.pk, day.weekday())
            samples = len(observed[key])
            if samples < 3:
                continue
            hits, negative = max((len(incidents.get((key, h), ())), -h) for h in range(0, 24, 2))
            if hits < 2:
                continue
            found = True
            hour = -negative
            peak = midnight(day).replace(hour=hour)
            start = peak - timedelta(minutes=30) if hour else peak
            covered = any(a < start + timedelta(minutes=30) and b > start for a, b in rounds[site.pk])
            rows.append(dict(site=site, day=day, hour=hour, start=start, covered=covered,
                             score=round(100 * hits / samples), hits=hits, samples=samples))
        if not found:
            quiet.append(site)
    rows.sort(key=lambda r: (r["covered"], -r["score"], r["start"]))
    return rows, quiet


@login_required
def prevention(request):
    manager(request.user)
    rows, quiet = recommendations(unit(request), timezone.localdate())
    return render(request, "feedback/prevention.html", dict(
        role="manager", rows=rows, quiet=quiet, pending=sum(not r["covered"] for r in rows)))
