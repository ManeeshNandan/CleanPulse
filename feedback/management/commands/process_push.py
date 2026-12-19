import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from pywebpush import webpush, WebPushException
from requests import RequestException

from feedback.mobile import configured
from feedback.models import Alert, PushDevice
from feedback.notifications import eligible


class Command(BaseCommand):
    help = "Send one grouped mobile notification per device with new actionable alerts."

    def handle(self, **options):
        if not configured():
            self.stdout.write("Push disabled")
            return
        devices = PushDevice.objects.filter(session__expire_date__gt=timezone.now(),
                                            user__is_active=True).select_related("session", "user")
        for device in devices.iterator():
            session = device.session.get_decoded()
            if (session.get("_auth_user_hash") != device.user.get_session_auth_hash()
                    or (device.user.is_superuser and session.get("hospital", 1) != device.hospital_id)):
                device.delete()
                continue
            rows = Alert.objects.filter(recipient=device.user, pk__gt=device.cursor,
                event__request__rating__location__hospital_id=device.hospital_id)
            newest = rows.first()
            if not newest:
                continue
            current = PushDevice.objects.filter(pk=device.pk, cursor=device.cursor,
                                                endpoint=device.endpoint, hospital=device.hospital)
            pending = rows.filter(read_at=None, pk__lte=newest.pk).exclude(event__request__status="done")
            if any(eligible(a) for a in pending.select_related("event__request__rating__location").iterator()):
                if not current.exists():
                    continue
                try:
                    webpush(subscription_info=dict(endpoint=device.endpoint, keys=device.keys),
                            data=json.dumps(dict(user=device.user_id, unit=device.hospital_id)),
                            vapid_private_key=settings.PUSH_PRIVATE,
                            vapid_claims={"sub": settings.PUSH_CONTACT}, timeout=5, ttl=60)
                except (WebPushException, RequestException, ValueError) as exc:
                    if getattr(getattr(exc, "response", None), "status_code", None) in (404, 410):
                        current.delete()
                    else:
                        self.stderr.write(f"Push failed for device {device.pk}")
                    continue
            current.update(cursor=newest.pk)
