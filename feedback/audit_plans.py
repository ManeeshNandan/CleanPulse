from calendar import monthrange
from datetime import date, timedelta

from django import forms
from django.contrib import messages
from django.db.models import Q, Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, get_object_or_404
from django.utils import timezone

from .models import AuditPlan, CleaningAudit, Hospital


def following(plan, today):
    if plan.frequency == "monthly":
        for offset in (0, 1):
            year, month = divmod(today.year * 12 + today.month - 1 + offset, 12)
            day = min(plan.first.day, monthrange(year, month+1)[1])
            candidate = date(year, month+1, day)
            if candidate > today:
                return candidate
    step = 7 if plan.frequency == "weekly" else 1
    return plan.due + timedelta(days=step * ((today-plan.due).days//step+1))


class PlanForm(forms.ModelForm):
    class Meta:
        model = AuditPlan
        fields = ["location", "department", "frequency", "first"]
        widgets = {"first": forms.DateInput(format="%Y-%m-%d", attrs={"type":"date"})}

    def clean_department(self):
        return " ".join(self.cleaned_data["department"].split())

    def clean_first(self):
        value = self.cleaned_data["first"]
        if not timezone.localdate() <= value <= date(9998,12,31):
            raise forms.ValidationError("Choose today or a future date.")
        return value


def manage(request, sites, plans):
    if request.POST["action"] == "schedule":
        form = PlanForm(request.POST)
        form.fields["location"].queryset = sites
        if not form.is_valid():
            return HttpResponseBadRequest("Check the location, department, frequency and first date.")
        data = form.cleaned_data
        first = data.pop("first")
        plan, created = AuditPlan.objects.get_or_create(**data, defaults={"first":first,"due":first})
        if not created:
            messages.error(request, "Schedule already exists. Resume it if paused.")
    else:
        pk = request.POST.get("plan","")
        if not pk.isdecimal() or len(pk)>18:
            return HttpResponseBadRequest()
        plan = get_object_or_404(plans, pk=pk)
        plan.active = request.POST["action"] == "resume"
        plan.save(update_fields=["active"])
    return redirect("audits")


def benchmarks(hospital, group):
    now = timezone.now()
    cutoff = now - timedelta(days=30)
    hospitals = Hospital.objects.order_by("name")
    if not group:
        hospitals = hospitals.filter(pk=hospital.pk)
    counts = CleaningAudit.objects.filter(location__hospital__in=hospitals,
        created__gte=now-timedelta(days=60), created__lte=now).values("location__hospital_id").annotate(
        hits=Sum("passed", filter=Q(created__gte=cutoff)),
        checks=Sum("total", filter=Q(created__gte=cutoff)),
        prior=Sum("passed", filter=Q(created__lt=cutoff)),
        old=Sum("total", filter=Q(created__lt=cutoff)))
    values = {x["location__hospital_id"]:x for x in counts}
    for hospital in hospitals:
        row = values.get(hospital.pk, {})
        current = 100*row["hits"]/row["checks"] if row.get("checks") else None
        previous = 100*row["prior"]/row["old"] if row.get("old") else None
        yield dict(name=hospital.name, current=current, previous=previous,
                   total=row.get("checks") or 0, old=row.get("old") or 0,
                   delta=current-previous if None not in (current,previous) else None)
