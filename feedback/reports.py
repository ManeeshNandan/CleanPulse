from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.db.models.functions import ExtractHour
from django.shortcuts import render, redirect
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .access import unit
from .models import Rating, Event, ReportSchedule
from .views import manager

PERIODS = ("daily", "weekly", "monthly")
DAY = timedelta(days=1)


def window(today, frequency):
    if frequency == "monthly":
        end = today.replace(day=1)
        return (end - DAY).replace(day=1), end
    if frequency == "weekly":
        end = today - timedelta(days=today.weekday())
        return end - 7 * DAY, end
    return today - DAY, today


def midnight(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def summary(hospital, frequency, today):
    start, end = window(today, frequency)
    previous, _ = window(start, frequency)
    lo, hi = midnight(start), midnight(end)
    ratings = Rating.objects.filter(location__hospital=hospital)
    current = ratings.filter(created_at__gte=lo, created_at__lt=hi)
    counts = current.aggregate(total=Count("pk"), poor=Count("pk", filter=Q(score=1)),
                               average=Count("pk", filter=Q(score=2)), good=Count("pk", filter=Q(score=3)))
    prior = ratings.filter(created_at__gte=midnight(previous), created_at__lt=lo, score=1).count()
    peak = (current.filter(score=1).annotate(hour=ExtractHour("created_at")).values("hour")
            .annotate(n=Count("pk")).order_by("-n", "hour").first())
    busiest = f"{peak['hour']:02}:00–{peak['hour']:02}:59 ({peak['n']})" if peak else "None"
    resolved = Event.objects.filter(request__rating__location__hospital=hospital, action="Resolved",
                                    created_at__gte=lo, created_at__lt=hi).count()
    return "\n".join([
        f"{hospital.name} · {frequency.title()} housekeeping report",
        f"{start} through {end - DAY} · {settings.TIME_ZONE}",
        f"Ratings received · {counts['total']}",
        f"Poor · {counts['poor']}   Average · {counts['average']}   Good · {counts['good']}",
        f"Poor ratings vs previous period · {counts['poor'] - prior:+d} (previously {prior})",
        f"Peak hour for poor ratings · {busiest}",
        f"Cleaning visits resolved · {resolved}",
    ])


@login_required
@require_http_methods(["GET", "POST"])
def reports(request):
    manager(request.user)
    hospital = unit(request)
    schedule = ReportSchedule.objects.filter(user=request.user, hospital=hospital).first()
    if request.method == "POST":
        if request.POST.get("hospital") != str(hospital.pk):
            raise PermissionDenied
        choices = [p for p in PERIODS if p in request.POST.getlist("frequency")]
        if choices and not request.user.email:
            messages.error(request, "Add an account email before subscribing.")
        else:
            ReportSchedule.objects.update_or_create(user=request.user, hospital=hospital,
                defaults=dict(frequencies=choices, destination=request.user.email))
            messages.success(request, "Report preferences saved.")
        return redirect("reports")
    today = timezone.localdate()
    return render(request, "feedback/reports.html", dict(
        role="manager", periods=PERIODS, schedule=schedule,
        ready=settings.ALERT_EMAIL and settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL,
        previews=[(p, summary(hospital, p, today)) for p in PERIODS],
        history=schedule.reportdelivery_set.order_by("-pk")[:12] if schedule else []))
