from datetime import timedelta
from statistics import median

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from .access import unit
from .models import CleaningRound, Request
from .notifications import staff
from .views import manager
from .workload import choose_backup, workload


def scorecards(hospital, days, now):
    live = workload(hospital, now)
    shifts = {r["person"].pk: r for r in live}
    cards = {u.pk: dict(person=u, shift=shifts.get(u.pk), jobs=0, rounds=0,
                        met=0, waits=[], pending=0)
             for u in staff(hospital).order_by("username")}
    period = (now - timedelta(days=days), now)
    tasks = Request.objects.filter(rating__location__hospital=hospital, queue="staff")
    for task in tasks.filter(status="done", resolved_at__range=period,
                             assigned_to_id__in=cards.keys()).iterator():
        card = cards[task.assigned_to_id]
        card["jobs"] += 1
        card["met"] += task.resolved_at <= task.due_at
        origin = task.reopened_at or task.created_at
        if task.started_at and origin <= task.started_at <= task.resolved_at:
            card["waits"].append((task.started_at-origin).total_seconds()/60)
    visits = CleaningRound.objects.filter(location__hospital=hospital, cancelled=None,
        completed__range=period, cleaner_id__in=cards.keys())
    for worker, completed, due in visits.values_list("cleaner_id", "completed", "due").iterator():
        cards[worker]["rounds"] += 1
        cards[worker]["met"] += completed <= due

    pending = list(tasks.filter(status__in=["new", "active"]).select_related("rating__location"))
    for task in pending:
        if task.assigned_to_id in cards:
            cards[task.assigned_to_id]["pending"] += 1
    suggestions = []
    loads = {pk: r["requests"] + r["rounds"] for pk, r in shifts.items()}
    available = [r for r in live if r["free"]]
    for task in sorted(pending, key=lambda t: (t.due_at, t.pk)):
        if not available:
            break
        if task.status != "new" or not task.rating.location.active:
            continue
        owner = shifts.get(task.assigned_to_id)
        if owner and loads[task.assigned_to_id] <= 1:
            continue
        pick = choose_backup(task, available)
        if pick:
            suggestions.append(dict(task=task, worker=pick["person"],
                                    local=task.rating.location_id in pick["places"]))
            available.remove(pick)
            if owner:
                loads[task.assigned_to_id] -= 1
    for card in cards.values():
        total = card["jobs"] + card["rounds"]
        card["total"] = total
        card["rate"] = round(100 * card["met"] / total) if total else None
        card["median"] = round(median(card["waits"]), 1) if card["waits"] else None
    return list(cards.values()), suggestions


@login_required
def overview(request):
    manager(request.user)
    days = 30 if request.GET.get("days") == "30" else 7
    cards, suggestions = scorecards(unit(request), days, timezone.now())
    return render(request, "feedback/scorecards.html", dict(
        role="manager", days=days, cards=cards, suggestions=suggestions,
        total=sum(r["total"] for r in cards)))
