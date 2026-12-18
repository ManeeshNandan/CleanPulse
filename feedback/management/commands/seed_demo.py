import random, uuid
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from feedback.models import Location, Rating, Request, Event


class Command(BaseCommand):
    help = "Add fictional demo locations and ratings; use only in an empty development database."

    def handle(self, *args, **kwargs):
        if Rating.objects.exists() or Location.objects.exists():
            self.stderr.write("Demo seeding skipped: existing data found.")
            return
        random.seed(7)
        sites = [
            Location.objects.create(name=name, building=building, floor=floor)
            for name, building, floor in [
                ("OPD Washroom", "Main Block", "Ground"),
                ("Emergency Waiting Area", "Emergency Block", "Ground"),
                ("Ward 3 Corridor", "Inpatient Block", "3"),
                ("Cafeteria", "Main Block", "1"),
                ("Reception Lobby", "Main Block", "Ground"),
                ("ICU Family Lounge", "Inpatient Block", "2"),
            ]
        ]
        now = timezone.now()
        for i in range(96):
            score = random.choices([1, 2, 3], weights=[14, 20, 66])[0]
            r = Rating.objects.create(
                location=random.choice(sites), score=score, submission_id=uuid.uuid4()
            )
            date = now - timedelta(hours=random.randint(0, 160))
            Rating.objects.filter(pk=r.pk).update(created_at=date)
            if score != 3:
                status = random.choice(
                    ["new", "done"] if score == 1 else ["new", "active", "done"]
                )
                t = Request.objects.create(
                    rating=r,
                    queue="staff" if score == 1 else "manager",
                    status=status,
                    started_at=date + timedelta(minutes=5) if status != "new" else None,
                    resolved_at=(
                        min(date + timedelta(minutes=20), now)
                        if status == "done"
                        else None
                    ),
                )
                Request.objects.filter(pk=t.pk).update(created_at=date)
                Event.objects.create(request=t, action="Demo feedback received")
        self.stdout.write(self.style.SUCCESS("Fictional demo data added."))
