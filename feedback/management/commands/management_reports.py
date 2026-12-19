from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from feedback.models import ReportSchedule, ReportDelivery
from feedback.notifications import managers
from feedback.reports import PERIODS, summary, window


class Command(BaseCommand):
    help = "Preview completed periods. Use --send for opted-in recipients."

    def add_arguments(self, parser):
        parser.add_argument("--send", action="store_true")

    def handle(self, **options):
        send = options["send"]
        if send and not (settings.ALERT_EMAIL and settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL):
            raise CommandError("Configure SMTP and enable ALERT_EMAIL first")
        today = timezone.localdate()
        cache = {}
        for schedule in ReportSchedule.objects.select_related("hospital", "user").iterator():
            hospital = schedule.hospital
            if not schedule.destination or schedule.destination != schedule.user.email:
                continue
            if not managers(hospital).filter(pk=schedule.user_id).exists():
                continue
            for period in PERIODS:
                if period not in schedule.frequencies:
                    continue
                start, _ = window(today, period)
                key = dict(schedule=schedule, frequency=period, start=start)
                if ReportDelivery.objects.filter(**key).exists():
                    continue
                index = (hospital.pk, period)
                if index not in cache:
                    cache[index] = summary(hospital, period, today)
                body = cache[index]
                if not send:
                    self.stdout.write(body)
                    continue
                delivery, claimed = ReportDelivery.objects.get_or_create(**key, defaults={"body": body})
                if not claimed:
                    continue
                try:
                    result = send_mail(f"CleanPulse · {period.title()} report · {start}", body,
                                       settings.DEFAULT_FROM_EMAIL, [schedule.destination])
                    delivery.state = "accepted" if result == 1 else "failed"
                except Exception:
                    delivery.state = "uncertain"
                delivery.save(update_fields=["state"])
                self.stdout.write(f"Report {delivery.pk} · {delivery.state}")
