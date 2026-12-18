from django.core.management.base import BaseCommand
from django.utils import timezone
from feedback.dispatch import escalate, reassign_unattended


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        now = timezone.now()
        reassign_unattended(now)
        self.stdout.write(str(escalate(now)))
