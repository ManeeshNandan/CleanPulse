from django.core.management.base import BaseCommand
from django.utils import timezone
from feedback.dispatch import escalate


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        self.stdout.write(str(escalate(timezone.now())))
