from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import get_random_string, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .access import rank, unit
from .display import snapshot
from .models import DisplayDevice, Location


def digest(code):
    return salted_hmac("cleanpulse.tv", code, algorithm="sha256").hexdigest()


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def devices(request):
    if rank(request.user) == "Staff":
        raise PermissionDenied
    hospital = unit(request)
    screens = DisplayDevice.objects.filter(hospital=hospital, revoked=False)
    locations = Location.objects.filter(hospital=hospital, active=True)
    code = None
    now = timezone.now()
    if request.method == "GET" and request.GET.get("health") == "1":
        return JsonResponse([{
            "id": str(d.pk), "waiting": bool(d.code_hash),
            "inactive": bool(d.location_id and not d.location.active),
            "remaining": (d.expires-now).total_seconds()*1000,
            "age": (now-d.last_seen).total_seconds()*1000 if d.last_seen else None,
        } for d in screens.select_related("location")], safe=False)
    if request.method == "POST":
        post = request.POST
        if post.get("unit") != str(hospital.pk):
            raise PermissionDenied
        action = post.get("action")
        if action in ("scope", "revoke") and (not post.get("device","").isdecimal() or len(post["device"])>18):
            return HttpResponseBadRequest()
        if action == "revoke":
            device = get_object_or_404(screens, pk=post.get("device"))
            screens.filter(pk=device.pk).update(revoked=True, token=None, code_hash=None)
            return redirect("devices")
        if "location" not in post:
            return HttpResponseBadRequest()
        raw = post["location"]
        if raw != "all" and (not raw.isdecimal() or len(raw)>18):
            return HttpResponseBadRequest()
        location = get_object_or_404(locations, pk=raw) if raw != "all" else None
        if action == "scope":
            device = get_object_or_404(screens, pk=post.get("device"), expires__gt=now)
            screens.filter(pk=device.pk).update(location=location)
            return redirect("devices")
        name = post.get("name","").strip()
        if action != "create" or not 1 <= len(name) <= 64:
            return HttpResponseBadRequest("Enter a screen name.")
        code = get_random_string(12, "ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
        screens.create(hospital=hospital, name=name, location=location,
                       code_hash=digest(code), expires=now+timedelta(minutes=10))
    return render(request, "feedback/devices.html", dict(
        role="manager", locations=locations, code=code, hospital=hospital,
        recent=now-timedelta(seconds=60), now=now,
        screens=screens.select_related("location").order_by("-pk")))


def paired(request):
    token = request.session.get("display_token")
    if not token or request.user.is_authenticated:
        return None
    device = DisplayDevice.objects.select_related("hospital","location").filter(
        token=token, revoked=False, expires__gt=timezone.now()).first()
    if device and device.location_id and (
            not device.location.active or device.location.hospital_id != device.hospital_id):
        return None
    return device


@never_cache
@require_http_methods(["GET","POST"])
def tv(request):
    if request.user.is_authenticated:
        return render(request, "feedback/pair.html", {"signed_in": True})
    error = False
    if request.method == "POST":
        code = request.POST.get("code","").replace("-","").replace(" ","").upper()
        token = uuid4()
        now = timezone.now()
        if len(code)==12 and DisplayDevice.objects.filter(
                code_hash=digest(code), revoked=False, expires__gt=now, token=None
        ).update(code_hash=None, token=token, expires=now+timedelta(days=30)):
            request.session.flush()
            request.session["display_token"] = str(token)
            request.session.set_expiry(30*86400)
            return redirect("tv")
        error = True
    elif paired(request):
        return render(request, "feedback/display.html", {"paired_tv": True})
    return render(request, "feedback/pair.html", {"error": error})


@never_cache
@require_GET
def tv_data(request):
    device = paired(request)
    if not device:
        return JsonResponse({"error":"Pairing required"}, status=403)
    DisplayDevice.objects.filter(pk=device.pk).update(last_seen=timezone.now())
    return snapshot(device.hospital, device.location)
