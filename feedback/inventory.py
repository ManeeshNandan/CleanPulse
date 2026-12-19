from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .access import unit
from .models import Location, StockEntry, Supply
from .views import role


class NewSupply(forms.Form):
    name = forms.CharField(max_length=80, label="Material")
    unit = forms.CharField(max_length=24, label="Unit (e.g. rolls)")
    balance = forms.IntegerField(min_value=0, max_value=999999, label="Opening stock")
    threshold = forms.IntegerField(min_value=0, max_value=999999, label="Low-stock threshold")


@transaction.atomic
def change(request, items, locations, action):
    post = request.POST
    if not post.get("item", "").isdecimal() or len(post["item"]) > 18:
        return HttpResponseBadRequest()
    item = get_object_or_404(items.select_for_update(), pk=post["item"])
    if post.get("revision") != str(item.revision):
        return HttpResponse("Stock changed. Refresh inventory and try again.", status=409)
    location = None
    if action in ("receive", "decline"):
        if not item.pending:
            return HttpResponse("No open request.", status=409)
        quantity = item.pending
        if action == "receive":
            if item.balance + quantity > 999999999:
                return HttpResponseBadRequest("Stock limit exceeded.")
            item.balance += quantity
        item.pending = 0
    else:
        try:
            quantity = forms.IntegerField(min_value=1, max_value=999999).clean(post.get("quantity"))
        except forms.ValidationError:
            return HttpResponseBadRequest("Use a positive whole quantity up to 999999.")
        if action == "use":
            if quantity > item.balance:
                return HttpResponseBadRequest("Insufficient stock. No changes made.")
            if post.get("location"):
                if not post["location"].isdecimal() or len(post["location"]) > 18:
                    return HttpResponseBadRequest()
                location = get_object_or_404(locations, pk=post["location"])
            item.balance -= quantity
        elif action == "request":
            if item.pending:
                return HttpResponse("A request is already pending.", status=409)
            item.pending = quantity
        else:
            return HttpResponseBadRequest()
    updated = items.filter(pk=item.pk, revision=item.revision).update(
        balance=item.balance, pending=item.pending, revision=F("revision")+1)
    if not updated:
        return HttpResponse("Stock changed. Refresh inventory.", status=409)
    item.entries.create(actor=request.user, action=action, location=location,
                        quantity=quantity, balance=item.balance)
    messages.success(request, f"{item.name} · {item.balance} {item.unit} on hand")
    return redirect("inventory")


@login_required
@require_http_methods(["GET", "POST"])
def inventory(request):
    hospital = unit(request)
    current = role(request.user)
    items = Supply.objects.filter(hospital=hospital)
    locations = Location.objects.filter(hospital=hospital, active=True)
    form = NewSupply()
    if request.method == "POST":
        action = request.POST.get("action")
        if request.POST.get("hospital") != str(hospital.pk):
            raise PermissionDenied
        if current == "staff" and action not in ("use", "request"):
            raise PermissionDenied
        if action != "create":
            return change(request, items, locations, action)
        form = NewSupply(request.POST)
        if form.is_valid():
            values = form.cleaned_data
            with transaction.atomic():
                item, created = items.get_or_create(hospital=hospital, name=values["name"], defaults=values)
                if created:
                    item.entries.create(actor=request.user, action="opening",
                                        quantity=item.balance, balance=item.balance)
                    return redirect("inventory")
            form.add_error("name", "This material already exists.")
    cards = list(items.annotate(used=Sum("entries__quantity", filter=Q(
        entries__action="use", entries__created__gte=timezone.now()-timedelta(days=7)
    ), default=0)).order_by("name"))
    cards.sort(key=lambda i: (not i.pending, i.balance > i.threshold))
    history = StockEntry.objects.filter(supply__hospital=hospital).select_related(
        "actor", "location", "supply").order_by("-pk")[:30]
    return render(request, "feedback/inventory.html", dict(
        role=current, items=cards, form=form, locations=locations, history=history,
        low=sum(i.balance <= i.threshold for i in cards), pending=sum(bool(i.pending) for i in cards)))
