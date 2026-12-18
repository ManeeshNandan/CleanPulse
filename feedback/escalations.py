from django import forms
from django.utils import timezone
from .workload import workload
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import render, redirect
from django.http import HttpResponse
from .access import rank, unit
from .models import Event
from .notifications import ESCALATIONS, STAGES, stage_users


class Rules(forms.Form):
    staged = forms.BooleanField(required=False, label="Enable staged escalation")
    head_delay = forms.IntegerField(min_value=1, max_value=1439, label="Head · minutes after deadline")
    it_delay = forms.IntegerField(min_value=2, max_value=1440, label="IT Manager · minutes after deadline")

    def clean(self):
        values = super().clean()
        if not self.errors and values["head_delay"] >= values["it_delay"]:
            raise forms.ValidationError("IT Manager must follow the Head within 24 hours.")
        return values


@login_required
def escalation_report(request):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    hospital = unit(request)
    form = Rules(initial={k:getattr(hospital,k) for k in Rules.base_fields})
    if request.method == "POST":
        if not request.user.is_superuser:
            raise PermissionDenied
        if request.POST.get("hospital") != str(hospital.pk):
            return HttpResponse("Hospital changed. Refresh before saving.", status=409)
        if "unattended_minutes" in request.POST:
            raw = request.POST["unattended_minutes"]
            if not raw.isascii() or not raw.isdigit() or len(raw)>4 or not 1 <= int(raw) <= 1440:
                return HttpResponse("Enter 1–1440 minutes.", status=400)
            buffer = request.POST.get("round_buffer",str(hospital.round_buffer))
            if not buffer.isascii() or not buffer.isdigit() or len(buffer)>3 or int(buffer)>120:
                return HttpResponse("Enter a round buffer of 0–120 minutes.",status=400)
            hospital.round_buffer = int(buffer)
            hospital.unattended_minutes = int(raw)
            hospital.auto_reassign = request.POST.get("auto_reassign") == "on"
            hospital.save(update_fields=["auto_reassign", "unattended_minutes", "round_buffer"])
            messages.success(request,"Automatic reassignment settings saved.")
            return redirect("escalations")
        form = Rules(request.POST)
        if form.is_valid():
            for k, value in form.cleaned_data.items():
                setattr(hospital,k,value)
            hospital.save(update_fields=list(form.cleaned_data))
            messages.success(request,"Escalation settings updated for "+hospital.name)
            return redirect("escalations")
    events = Event.objects.filter(
        request__rating__location__hospital=hospital, action__in=(*ESCALATIONS, "Automatic reassignment", "Released to shared queue", "No backup available")
    ).select_related("request__rating__location").prefetch_related(
        "alert_set__recipient"
    ).order_by("-created_at","-pk")
    stages = [(stage, delay, stage_users(hospital, stage).count())
              for stage,delay in zip(STAGES,(0,hospital.head_delay,hospital.it_delay))]
    team = workload(hospital, timezone.now())
    return render(request,"feedback/escalations.html",dict(
        team=team, available=sum(row["free"] for row in team),
        role="manager",hospital=hospital,form=form,stages=stages,
        page=Paginator(events,25).get_page(request.GET.get("page")),
    ))
