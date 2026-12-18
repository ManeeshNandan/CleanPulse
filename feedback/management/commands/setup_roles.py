from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group


class Command(BaseCommand):
    help = "Create the housekeeping access groups."

    def handle(self, *args, **kwargs):
        for name in [
            "Housekeeping Heads",
            "Housekeeping Managers",
            "Housekeeping Staff",
        ]:
            Group.objects.get_or_create(name=name)
        self.stdout.write(self.style.SUCCESS("Housekeeping access groups ready."))
