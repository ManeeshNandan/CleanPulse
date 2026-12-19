from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import ExtractHour

from .models import Rating
from .reports import midnight


def executive(report, query):
    hours = range(0, 24, 2)
    rows = report["rows"]
    totals = report["totals"]
    ratings = Rating.objects.filter(
        created_at__gte=midnight(report["start"]),
        created_at__lt=midnight(report["end"] + timedelta(days=1)))
    counts = defaultdict(lambda: [0, 0])
    grouped = ratings.annotate(hour=ExtractHour("created_at")).values(
        "location__hospital_id", "hour").annotate(
            volume=Count("pk"), poor=Count("pk", filter=Q(score=1)))
    for record in grouped:
        key = record["location__hospital_id"], record["hour"] // 2 * 2
        counts[key][0] += record["volume"]
        counts[key][1] += record["poor"]
    peak = max((v[1] for v in counts.values()), default=0)
    focus = None
    for row in rows:
        row["cells"] = []
        if row["total"]:
            row["gap"] = round(100 * (row["poor"]/row["total"] -
                                       totals["poor"]/totals["total"]), 1)
        for hour in hours:
            volume, poor = counts[row["pk"], hour]
            token = f'{row["pk"]}-{hour}'
            cell = dict(token=token, hour=hour, volume=volume, poor=poor,
                        level=(4 * poor + peak - 1) // peak if peak else 0)
            row["cells"].append(cell)
            if volume and (query == token or (not query and focus is None and poor == peak)):
                focus = dict(**cell, name=row["name"], hospital=row["pk"], end=hour+2)
    if focus:
        focus["locations"] = (ratings.filter(location__hospital_id=focus["hospital"],
            created_at__hour__in=[focus["hour"], focus["hour"]+1])
            .values("location_id", "location__name")
            .annotate(volume=Count("pk"), poor=Count("pk", filter=Q(score=1)))
            .order_by("-poor", "-volume", "location__name"))
    report.update(hours=hours, focus=focus, peak=peak)
