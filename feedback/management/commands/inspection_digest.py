from smtplib import SMTPRecipientsRefused, SMTPResponseException
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from feedback.models import Hospital, ReviewDigest
from feedback.notifications import managers
from feedback.reminders import overdue


class Command(BaseCommand):
    help = "Send one overdue inspection summary per manager and hospital per local day."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        dry = options["dry_run"]
        if not dry and not (settings.ALERT_EMAIL and settings.INSPECTION_DIGEST):
            self.stdout.write("Inspection email disabled")
            return
        now = timezone.now()
        day = timezone.localdate(now)
        sent = failed = 0
        for hospital in Hospital.objects.all():
            counts = overdue(hospital, now)
            if not sum(counts.values()):
                continue
            users = managers(hospital).exclude(email="")
            if dry:
                self.stdout.write(f"{hospital.pk} · {sum(counts.values())} overdue · {users.count()} eligible accounts")
                continue
            body = (
                f"{hospital.name} · {day}\n"
                f"Complaint visits overdue: {counts['complaints']}\n"
                f"Scheduled rounds overdue: {counts['rounds']}\n"
                f"Review target: {hospital.inspection_minutes} minutes.\n"
                f"Select this hospital after signing in to review pending work.\n"
                f"{settings.PUBLIC_BASE_URL}/outcomes/?late=1#waiting"
            )
            for user in users:
                digest, created = ReviewDigest.objects.get_or_create(
                    hospital=hospital, recipient=user, day=day,
                    defaults=dict(**counts, destination=user.email,
                                  subject="CleanPulse · Overdue inspections", body=body)
                )
                if not created:
                    continue
                try:
                    accepted = send_mail(digest.subject, digest.body,
                                         settings.DEFAULT_FROM_EMAIL, [digest.destination])
                    if not accepted:
                        digest.rejected = True
                        digest.issue = "Mail backend returned zero"
                except Exception as exc:
                    digest.issue = type(exc).__name__[:100]
                    if isinstance(exc, (SMTPRecipientsRefused, SMTPResponseException)):
                        digest.rejected = True
                        if isinstance(exc, SMTPResponseException):
                            digest.issue += f" ({exc.smtp_code})"
                    self.stderr.write(f"Digest {digest.pk}: {type(exc).__name__}")
                    accepted = 0
                if accepted:
                    digest.accepted = timezone.now()
                    digest.save(update_fields=["accepted"])
                    sent += 1
                else:
                    digest.save(update_fields=["issue", "rejected"])
                    failed += 1
        self.stdout.write(f"Accepted {sent}, failed {failed}")
        if failed:
            raise CommandError("Some digest deliveries failed. Check the mail server before retrying.")
