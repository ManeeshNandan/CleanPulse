from datetime import timedelta
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from .access import unit
from .models import ReviewDigest


@login_required
@never_cache
def digest_log(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    hospital = unit(request)
    days = 30 if request.GET.get("days") == "30" else 7
    today = timezone.localdate()
    qs = ReviewDigest.objects.filter(
        hospital=hospital, day__range=(today - timedelta(days=days-1), today)
    ).select_related("recipient").order_by("-created", "-pk")
    cutoff = timezone.now() - timedelta(minutes=5)
    waiting = Q(accepted=None, rejected=False, issue="", created__gt=cutoff)
    rules = {
        "Accepted": Q(accepted__isnull=False),
        "Failed": Q(rejected=True, accepted=None),
        "Uncertain": Q(accepted=None, rejected=False) & ~waiting,
        "Sending": waiting,
    }
    counts = {name: qs.filter(rule).count() for name, rule in rules.items()}
    state = request.GET.get("state", "")
    if state in rules:
        qs = qs.filter(rules[state])
    else:
        state = ""
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    for row in page:
        if row.accepted:
            row.status = "Accepted"
        elif row.rejected:
            row.status = "Failed"
        elif row.issue or row.created <= cutoff:
            row.status = "Uncertain"
        else:
            row.status = "Sending"
    return render(request, "feedback/digests.html", dict(
        hospital=hospital, days=days, counts=counts, state=state,
        role="manager", page=page,
        enabled=settings.ALERT_EMAIL and settings.INSPECTION_DIGEST,
    ))
