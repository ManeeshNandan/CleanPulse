from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .access import unit
from .models import Hospital


class BrandForm(forms.ModelForm):
    class Meta:
        model = Hospital
        fields = ["brand_name", "brand_mark", "brand_color",
                  "show_sentiment", "show_trend", "show_hotspots"]
        labels = {"brand_mark": "Symbol", "brand_color": "Accent colour",
                  "show_sentiment": "Cleanliness sentiment", "show_trend": "Feedback trend",
                  "show_hotspots": "Areas needing attention"}
        widgets = {"brand_name": forms.TextInput(attrs={"placeholder": "CleanPulse"})}


@login_required
@require_http_methods(["GET", "POST"])
def branding(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    hospital = unit(request)
    if request.method == "POST":
        if request.POST.get("hospital") != str(hospital.pk):
            raise PermissionDenied
        if request.POST.get("action") == "reset":
            defaults = Hospital()
            Hospital.objects.filter(pk=hospital.pk).update(**{
                field: getattr(defaults, field) for field in BrandForm.Meta.fields})
            messages.success(request, "Default appearance restored.")
            return redirect("branding")
        form = BrandForm(request.POST, instance=hospital)
        if form.is_valid():
            form.save(commit=False).save(update_fields=BrandForm.Meta.fields)
            messages.success(request, "Hospital appearance saved.")
            return redirect("branding")
    else:
        form = BrandForm(instance=hospital)
    return render(request, "feedback/branding.html", {"form": form, "role": "manager"})
