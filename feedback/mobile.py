import json
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .access import unit
from .models import PushDevice
from .views import inbox


def configured():
    return bool(settings.PUSH_PRIVATE and settings.PUSH_PUBLIC and settings.PUSH_CONTACT)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def mobile(request):
    rows = inbox(request)
    hospital = unit(request)
    devices = PushDevice.objects.filter(session_id=request.session.session_key, user=request.user)
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            if data == {"disable": True}:
                devices.delete()
            else:
                url = data["endpoint"]
                parsed = urlsplit(url)
                if (not configured() or len(url) > 2048 or parsed.scheme != "https"
                        or parsed.netloc not in {"fcm.googleapis.com", "updates.push.services.mozilla.com",
                                                "web.push.apple.com", "wns2-pn1p.notify.windows.com"}
                        or not parsed.path.startswith("/") or parsed.fragment):
                    raise ValueError
                keys = {k: data["keys"][k] for k in ("auth", "p256dh")}
                if not all(re.fullmatch(r"[A-Za-z0-9_-]+", v) and len(v) == n
                           for v, n in zip(keys.values(), (22, 87))):
                    raise ValueError
                if PushDevice.objects.filter(endpoint=url).exclude(session_id=request.session.session_key).exists():
                    return JsonResponse({"error": "Device already registered"}, status=409)
                devices.update_or_create(session_id=request.session.session_key,
                    defaults=dict(user=request.user, hospital=hospital, endpoint=url, keys=keys,
                                  cursor=rows.values_list("pk", flat=True).first() or 0))
        except (ValueError, TypeError, KeyError, AttributeError):
            return JsonResponse({"error": "Unsupported subscription"}, status=400)
    return JsonResponse(dict(user=request.user.pk, unit=hospital.pk,
        unread=rows.filter(read_at=None).count(), active=devices.filter(hospital=hospital).exists(),
        key=settings.PUSH_PUBLIC if configured() else ""))
