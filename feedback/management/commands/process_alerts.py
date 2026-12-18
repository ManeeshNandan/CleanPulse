from django.core.management.base import BaseCommand
from django.utils import timezone
from feedback.dispatch import escalate, reassign_unattended
from feedback.notifications import process
from feedback.models import WorkerStatus


class Command(BaseCommand):
    help = "Check overdue requests and send up to 100 pending emails."

    def handle(self, *args, **kwargs):
        start = timezone.now()
        WorkerStatus.objects.update_or_create(pk=1, defaults={"started": start})
        moved = reassign_unattended(start)
        late = escalate(start)
        sent = process()
        WorkerStatus.objects.filter(pk=1, started=start).update(
            completed=timezone.now(), accepted=sent
        )
        self.stdout.write(f"Unattended processed {moved}, escalated {late}, SMTP accepted {sent}")
