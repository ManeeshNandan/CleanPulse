from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone
from .access import rank, unit
from .models import Issue, Location, Rating

translations = {
    "en": (
        "What needs attention? (optional)",
        [label for _, label in Issue.Kind.choices],
    ),
    "ml": (
        "എന്താണ് പ്രശ്നം? (നിർബന്ധമില്ല)",
        [
            "വൃത്തിയില്ലാത്ത തറ",
            "ദുർഗന്ധം",
            "നിറഞ്ഞ മാലിന്യപ്പെട്ടി",
            "ആവശ്യമായ സാധനങ്ങളില്ല",
            "നനഞ്ഞ തറ",
            "വൃത്തിയില്ലാത്ത പ്രതലങ്ങൾ",
            "മറ്റുള്ളവ",
        ],
    ),
    "hi": (
        "क्या समस्या है? (वैकल्पिक)",
        [
            "गंदा फ़र्श",
            "बदबू",
            "भरा हुआ कूड़ादान",
            "ज़रूरी सामान नहीं है",
            "गीला फ़र्श",
            "गंदी सतहें",
            "अन्य",
        ],
    ),
}


def choices(lang):
    prompt, labels = translations[lang]
    return dict(prompt=prompt, items=list(zip(Issue.Kind.values, labels)))


@login_required
def issues(request):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    days = (
        int(request.GET["days"]) if request.GET.get("days") in ("7", "14", "28") else 7
    )
    now = timezone.now()
    start = now - timedelta(days=days)
    locations = Location.objects.filter(hospital=unit(request))
    selected = request.GET.get("location", "")
    ids = {str(loc.pk): loc for loc in locations}
    if selected not in ids:
        selected = ""
    source = Rating.objects.filter(
        location__hospital=unit(request),
        score__in=(1, 2),
        created_at__gte=start - timedelta(days=days),
        created_at__lt=now,
    )
    if selected:
        source = source.filter(location=ids[selected])
    recent = source.filter(created_at__gte=start)
    total = recent.count()
    tagged = recent.filter(issues__isnull=False).distinct().count()
    counts = (
        Issue.objects.filter(rating__in=source)
        .values("kind")
        .annotate(
            current=Count("pk", filter=Q(rating__created_at__gte=start)),
            previous=Count("pk", filter=Q(rating__created_at__lt=start)),
        )
    )
    breakdown = []
    for row in counts:
        row.update(
            label=Issue.Kind(row["kind"]).label,
            delta=row["current"] - row["previous"],
            pct=round(100 * row["current"] / total) if total else 0,
        )
        breakdown.append(row)
    breakdown.sort(key=lambda row: (-row["current"], row["label"]))
    repeats = (
        Issue.objects.filter(rating__in=recent)
        .values("rating__location_id", "kind")
        .annotate(
            n=Count("pk"),
            active=Count(
                "pk", filter=Q(rating__service_request__status__in=("new", "active"))
            ),
        )
        .filter(n__gte=2)
        .order_by("-n", "rating__location_id", "kind")
    )
    pairs = [
        dict(
            site=ids[str(row["rating__location_id"])],
            label=Issue.Kind(row["kind"]).label,
            **row
        )
        for row in repeats
    ]
    return render(
        request,
        "feedback/issues.html",
        dict(
            role="manager",
            locations=locations,
            selected=selected,
            days=days,
            periods=[7, 14, 28],
            total=total,
            tagged=tagged,
            untagged=total - tagged,
            breakdown=breakdown,
            pairs=pairs,
        ),
    )
