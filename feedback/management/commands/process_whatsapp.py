import json
from datetime import timedelta
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from feedback.models import Alert
from feedback.notifications import eligible


def submit(url, alert):
    task = alert.event.request
    payload = dict(user_id=alert.recipient_id, hospital_id=task.rating.location.hospital_id,
                   reference=task.reference, title=alert.title,
                   due_at=task.due_at.isoformat(), request_id=str(task.public_id))
    conn = HTTPSConnection(url.hostname, url.port, timeout=5)
    try:
        conn.request("POST", url.path or "/", json.dumps(payload), {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + settings.WA_TOKEN,
            "Idempotency-Key": f"cleanpulse-wa-{alert.pk}",
        })
        code = conn.getresponse().status
        if 200 <= code < 300:
            return "accepted"
        return "rejected" if 300 <= code < 500 else "uncertain"
    except (OSError, HTTPException, ValueError):
        return "uncertain"
    finally:
        conn.close()


class Command(BaseCommand):
    help = "Submit queued WhatsApp alerts to the hospital gateway."

    def handle(self, **options):
        now = timezone.now()
        Alert.objects.filter(wa_state="sending", wa_updated__lt=now-timedelta(minutes=10)
                             ).update(wa_state="uncertain", wa_updated=now)
        if not settings.WA_GATEWAY and not settings.WA_TOKEN:
            self.stdout.write("WhatsApp disabled")
            return
        url = urlsplit(settings.WA_GATEWAY)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.query or url.fragment or not settings.WA_TOKEN):
            raise CommandError("Provide an HTTPS gateway without credentials or query and a separate token")
        queue = Alert.objects.filter(wa_state="queued")
        for pk in list(queue.order_by("pk").values_list("pk", flat=True)[:100]):
            if not queue.filter(pk=pk).update(wa_state="sending", wa_updated=timezone.now()):
                continue
            alert = Alert.objects.select_related("event__request__rating__location").get(pk=pk)
            state = "skipped"
            if alert.recipient_id in settings.WA_USERS and eligible(alert):
                state = submit(url, alert)
            Alert.objects.filter(pk=pk, wa_state="sending").update(
                wa_state=state, wa_updated=timezone.now())
            self.stdout.write(f"Alert {pk} · {state}")
