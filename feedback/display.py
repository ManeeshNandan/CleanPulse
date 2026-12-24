from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .access import rank, unit
from .models import CleaningRound, Request


@never_cache
@login_required
@require_GET
def display(request, feed=False):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    hospital = unit(request)
    if not feed:
        return render(request, "feedback/display.html", {"hospital": hospital})
    if (request.GET.get("unit") != str(hospital.pk)
            or request.GET.get("user") != str(request.user.pk)):
        return JsonResponse({"error": "Session changed"}, status=403)
    return snapshot(hospital)


def snapshot(hospital, location=None):
    now = timezone.now()
    jobs = Request.objects.filter(
        rating__location__hospital=hospital, status__in=["new", "active"]
    ).select_related("rating__location").only(
        "public_id", "queue", "status", "assigned_to_id", "created_at", "reopened_at",
        "target", "rating__location__name")
    visits = CleaningRound.objects.filter(
        location__hospital=hospital, cancelled=None, completed=None,
        due__gte=now-timedelta(hours=24), starts__lte=now+timedelta(hours=2)
    ).select_related("location").only("starts", "due", "location__name")
    if location is not None:
        jobs = jobs.filter(rating__location=location)
        visits = visits.filter(location=location)
    return JsonResponse({
        "hospital": hospital.name + (" · " + location.name if location else ""), "brand": hospital.brand_name or "CleanPulse",
        "now": int(now.timestamp()*1000),
        "jobs": [dict(ref=t.reference, place=t.rating.location.name,
                      status="In progress" if t.status == "active" else
                      "Manager review" if t.queue == "manager" else
                      "Assigned" if t.assigned_to_id else "Unassigned",
                      due=int(t.due_at.timestamp()*1000)) for t in jobs],
        "rounds": [dict(ref=f"R-{v.pk}", place=v.location.name,
                        start=int(v.starts.timestamp()*1000),
                        due=int(v.due.timestamp()*1000)) for v in visits],
    })
