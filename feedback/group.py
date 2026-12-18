from datetime import timedelta
from .models import CleaningRound
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User, Group
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django import forms
from .access import rank, unit, groups, allowed, local_users
from .models import Hospital, Membership, Request, Shift
from django.utils import timezone


class PortalForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        try:
            actual = rank(user)
        except PermissionDenied:
            raise ValidationError("Invalid account")
        if self.request.path == "/login/staff/" and actual != "Staff":
            raise ValidationError("Staff only")
        if self.request.path == "/login/manager/" and actual == "Staff":
            raise ValidationError("Management only")


class Portal(LoginView):
    authentication_form = PortalForm
    redirect_authenticated_user = True


class NewAccount(UserCreationForm):
    email = forms.EmailField(required=False)
    position = forms.ChoiceField()

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "position"]
        labels = {"username": "Employee ID"}

    def __init__(self, titles, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["position"].choices = [(t, t) for t in titles]


@login_required
@require_POST
def switch(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    request.session["hospital"] = get_object_or_404(
        Hospital, pk=request.POST.get("hospital")
    ).pk
    if request.POST.get("compare") in ("7", "14", "28"):
        return redirect("/compare/?days=" + request.POST["compare"])
    return redirect("dashboard")


@login_required
@transaction.atomic
def team(request):
    title = rank(request.user)
    titles = allowed[title]
    if not titles:
        raise PermissionDenied
    site = unit(request)
    users = local_users(
        User.objects.filter(
            is_superuser=False, groups__name__in=groups.values()
        ).distinct(),
        site,
    )
    form = NewAccount(titles)
    if request.method == "POST":
        op = request.POST.get("op", "create")
        if op in ("hospital", "rename"):
            if not request.user.is_superuser:
                raise PermissionDenied
            name = request.POST.get("name", "").strip()
            if (
                not name
                or len(name) > 100
                or Hospital.objects.filter(name__iexact=name).exists()
            ):
                messages.error(request, "Enter a unique hospital name.")
            elif op == "rename":
                site.name = name
                site.save(update_fields=["name"])
            else:
                request.session["hospital"] = Hospital.objects.create(name=name).pk
            return redirect("team")
        if op == "toggle":
            target = get_object_or_404(users, pk=request.POST.get("user"))
            if rank(target) not in titles or target.is_staff:
                raise PermissionDenied
            if target.is_active and (
                Request.objects.filter(assigned_to=target)
                .exclude(status="done")
                .exists()
                or CleaningRound.objects.filter(
                    assigned=target,
                    completed=None,
                    cancelled=None,
                    due__gte=timezone.now() - timedelta(hours=24),
                ).exists()
                or Shift.objects.filter(worker=target, end__gt=timezone.now()).exists()
            ):
                messages.error(
                    request, "Clear open assignments, shifts and cleaning rounds first."
                )
            else:
                target.is_active = not target.is_active
                target.save(update_fields=["is_active"])
            return redirect("team")
        form = NewAccount(titles, request.POST)
        if form.is_valid():
            user = form.save()
            user.groups.add(
                Group.objects.get_or_create(name=groups[form.cleaned_data["position"]])[
                    0
                ]
            )
            Membership.objects.create(user=user, hospital=site)
            messages.success(request, "Account created for " + user.username)
            return redirect("team")
    members = [(u, rank(u)) for u in users.order_by("username") if rank(u) in titles]
    return render(
        request, "feedback/team.html", dict(form=form, members=members, role="manager")
    )


faces = list("😡😠😞🙁😕😐🙂😊😄😍🤩")
defaults = [
    ("😞", "Poor", 1),
    ("😐", "Average", 2),
    ("😊", "Good", 3),
    ("😄", "Very good", 3),
    ("🤩", "Excellent", 3),
]


@login_required
def scale(request):
    if rank(request.user) not in ("IT Manager", "Head"):
        raise PermissionDenied
    site = unit(request)
    if request.method == "POST":
        if "reset" in request.POST:
            options = []
        else:
            options = []
            for i in range(5):
                if str(i) not in request.POST.getlist("enabled"):
                    continue
                face = request.POST.get(f"face{i}")
                label = request.POST.get(f"label{i}", "").strip()
                route = request.POST.get(f"route{i}")
                if (
                    face not in faces
                    or not 1 <= len(label) <= 24
                    or route not in ("1", "2", "3")
                ):
                    break
                options.append(dict(face=face, label=label, score=int(route)))
            if (
                len(options) != len(request.POST.getlist("enabled"))
                or {o["score"] for o in options} != {1, 2, 3}
                or len({o["face"] for o in options}) != len(options)
                or len({o["label"].casefold() for o in options}) != len(options)
            ):
                messages.error(
                    request,
                    "Use 3–5 unique faces and labels with at least one choice for each route.",
                )
                return redirect("scale")
        site.scale = options
        site.save(update_fields=["scale"])
        messages.success(request, "Feedback settings saved for " + site.name)
        return redirect("scale")
    opts = list(site.scale)
    n = len(opts) or 3
    for f, l, s in defaults[len(opts) :]:
        opts.append(dict(face=f, label=l, score=s))
    return render(
        request,
        "feedback/scale.html",
        dict(role="manager", opts=opts, n=n, faces=faces),
    )
