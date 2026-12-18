from collections import Counter, defaultdict
from datetime import timedelta

from .models import CleaningRound, Request, Shift
from .notifications import staff


def workload(hospital, now):
    """Build the same on-shift snapshot for the manager view and dispatch."""
    coverage = defaultdict(dict)
    shifts = Shift.objects.filter(
        location__hospital=hospital, location__active=True,
        start__lte=now, end__gt=now,
    )
    for worker, place, name in shifts.values_list("worker_id", "location_id", "location__name"):
        coverage[worker][place] = name
    people = list(staff(hospital).filter(pk__in=coverage.keys()).order_by("username"))
    if not people:
        return []
    requests = Request.objects.filter(rating__location__hospital=hospital, queue="staff")
    visits = CleaningRound.objects.filter(location__hospital=hospital, cancelled=None)
    pending = Counter(requests.filter(status__in=["active","new"]).values_list("assigned_to_id",flat=True))
    protected = Counter(visits.filter(
        completed=None, due__gte=now-timedelta(hours=24),
        starts__lte=now+timedelta(minutes=hospital.round_buffer),
    ).values_list("assigned_id",flat=True))
    period = (now-timedelta(hours=8), now)
    recent = Counter(requests.filter(status="done", resolved_at__range=period).values_list("assigned_to_id",flat=True))
    recent.update(visits.filter(completed__range=period).values_list("cleaner_id",flat=True))
    return [
        dict(person=p, places=coverage[p.pk], requests=pending[p.pk],
             rounds=protected[p.pk], recent=recent[p.pk],
             free=not (pending[p.pk] or protected[p.pk]))
        for p in people
    ]


def choose_backup(task, rows):
    site = task.rating.location_id
    candidates = (r for r in rows if r["free"] and r["person"].pk != task.assigned_to_id)
    return min(candidates, key=lambda r: (
        site not in r["places"], r["recent"], r["person"].pk
    ), default=None)
