from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from .access import rank, unit
from .models import Request, CleaningRound


def overdue(hospital, now):
    cutoff = now - timedelta(minutes=hospital.inspection_minutes)
    complaints = Request.objects.filter(
        rating__location__hospital=hospital, queue="staff", status="done",
        verified_at=None, resolved_at__lt=cutoff
    ).count()
    rounds = CleaningRound.objects.filter(
        location__hospital=hospital, cancelled=None, reviewed=None, completed__lt=cutoff
    ).count()
    return {"complaints": complaints, "rounds": rounds}


@login_required
@never_cache
def reminders(request):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    hospital = unit(request)
    return JsonResponse(dict(hospital=hospital.pk, **overdue(hospital, timezone.now())))
