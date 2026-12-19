from django.contrib.auth.models import User, Group
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import Location, Rating, Request, Event
import uuid


@override_settings(
    SECURE_SSL_REDIRECT=False,
    SESSION_COOKIE_SECURE=False,
    CSRF_COOKIE_SECURE=False,
    PUBLIC_BASE_URL="https://feedback.example.org",
)
class WorkflowTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name="OPD Washroom")
        self.staff = User.objects.create_user("staff", password="staff-test-password")
        self.manager = User.objects.create_user(
            "manager", password="manager-test-password"
        )
        self.other = User.objects.create_user("other", password="other-test-password")
        self.staff.groups.add(Group.objects.create(name="Housekeeping Staff"))
        self.manager.groups.add(Group.objects.create(name="Housekeeping Managers"))
        self.rate = reverse("rate", args=[self.location.public_id])

    def submit(self, score):
        token = self.client.get(self.rate).context["token"]
        response = self.client.post(
            self.rate, {"score": score, "token": token, "comment": "Test"}
        )
        self.assertEqual(response.status_code, 302)
        return token

    def action(self, task, operation, status=302):
        r = self.client.post(
            reverse("action", args=[task.public_id]),
            {"operation": operation, "note": "Test resolution", "cycle": task.cycle},
        )
        self.assertEqual(r.status_code, status)

    def test_routing_and_idempotence(self):
        token = self.submit(1)
        self.submit(2)
        self.submit(3)
        self.assertEqual(Rating.objects.count(), 3)
        self.assertEqual(Request.objects.count(), 2)
        self.assertEqual(Request.objects.get(rating__score=1).queue, "staff")
        self.assertEqual(Request.objects.get(rating__score=2).queue, "manager")
        self.client.post(self.rate, {"score": 1, "token": token})
        self.assertEqual(Rating.objects.count(), 3)

    def test_permissions_and_workflow(self):
        self.submit(1)
        self.submit(2)
        poor = Request.objects.get(rating__score=1)
        fair = Request.objects.get(rating__score=2)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/locations/").status_code, 403)
        self.action(fair, "start", 403)
        self.action(poor, "start")
        self.action(poor, "resolve")
        poor.refresh_from_db()
        self.assertEqual(poor.status, "done")
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/locations/").status_code, 200)
        self.action(fair, "delegate")
        fair.refresh_from_db()
        self.assertEqual(fair.queue, "staff")
        self.assertEqual(Event.objects.filter(request=poor).count(), 3)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_qr_and_export(self):
        self.client.force_login(self.manager)
        r = self.client.get(reverse("poster", args=[self.location.public_id]))
        self.assertContains(r, "https://feedback.example.org" + self.rate)
        image = self.client.get(reverse("qr_image", args=[self.location.public_id]))
        self.assertEqual(image["Content-Type"], "image/png")
        self.assertTrue(image.content.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get(reverse("export")).status_code, 200)

    def test_inactive_and_invalid(self):
        token = self.client.get(self.rate).context["token"]
        self.assertContains(
            self.client.post(self.rate, {"token": token, "score": 9}), "Please select"
        )
        self.assertEqual(Rating.objects.count(), 0)
        self.location.active = False
        self.location.save()
        self.assertEqual(self.client.get(self.rate).status_code, 404)

    def test_unauthenticated(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get(self.rate).status_code, 200)

    def test_target_and_escalation(self):
        from django.utils import timezone
        from datetime import timedelta

        self.submit(1)
        self.client.force_login(self.manager)
        url = reverse("configure", args=[self.location.public_id])
        self.client.post(url, {"minutes": "8"})
        self.assertEqual(Request.objects.get().target, timedelta(minutes=30))
        self.submit(2)
        t = Request.objects.get(queue="manager")
        self.assertEqual(t.target, timedelta(minutes=8))
        Request.objects.filter(pk=t.pk).update(
            created_at=timezone.now() - timedelta(minutes=9)
        )
        for _ in range(2):
            page = self.client.get("/?status=late")
            self.assertContains(page, t.reference)
            self.assertEqual(page.context["metrics"]["overdue"], 1)
        self.assertEqual(t.events.filter(action="Escalated to manager").count(), 1)
        self.action(t, "start")
        self.action(t, "resolve")
        self.assertEqual(
            self.client.get("/?status=late").context["metrics"]["overdue"], 0
        )

    def test_roster(self):
        from .models import Shift
        from django.utils import timezone
        from datetime import timedelta

        now = timezone.localtime()
        url = reverse("configure", args=[self.location.public_id])
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url, {"minutes": "20"}).status_code, 403)
        self.client.force_login(self.manager)
        slot = {
            "start": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "end": (now + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M"),
            "worker": self.staff.pk,
        }
        for _ in range(2):
            self.client.post(url, slot)
        self.assertEqual(Shift.objects.count(), 1)
        self.submit(1)
        t = Request.objects.get()
        self.assertEqual(t.assigned_to, self.staff)
        self.action(t, "start", 403)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get("/?status=mine"), t.reference)
        self.action(t, "start")
        self.action(t, "resolve")

    def test_language(self):
        for lang, word in [("ml", "മോശം"), ("hi", "खराब"), ("en", "Poor")]:
            url = self.rate + "?lang=" + lang
            page = self.client.get(url)
            self.assertContains(page, word)
            response = self.client.post(
                url, {"score": 3, "token": page.context["token"]}, follow=True
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["t"]["saved"])

    def test_private_photos(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.submit(1)
        task = Request.objects.get()
        self.client.force_login(self.staff)
        url = reverse("action", args=[task.public_id])
        self.client.post(
            url, {"operation": "start", "photo": SimpleUploadedFile("fake.jpg", b"bad")}
        )
        task.refresh_from_db()
        self.assertEqual(task.status, "new")
        data = io.BytesIO()
        Image.new("RGB", (10, 10)).save(data, "PNG")
        for op in ["start", "resolve"]:
            self.client.post(
                url,
                {
                    "operation": op,
                    "photo": SimpleUploadedFile("photo.png", data.getvalue()),
                },
            )
        self.assertEqual(task.photos.count(), 2)
        link = reverse("photo", args=[task.public_id, "before"])
        self.assertEqual(self.client.get(link)["Content-Type"], "image/jpeg")
        self.other.groups.add(Group.objects.get(name="Housekeeping Staff"))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(link).status_code, 403)
        self.client.force_login(self.manager)
        self.assertContains(self.client.get("/?status=done"), "Before photo")

    def test_inbox_visibility(self):
        from .models import Alert

        self.submit(1)
        self.submit(2)
        self.submit(3)
        self.assertEqual(Alert.objects.count(), 2)
        staff_alert = Alert.objects.get(recipient=self.staff)
        manager_alert = Alert.objects.get(recipient=self.manager)
        self.assertEqual(staff_alert.state, "disabled")
        self.client.force_login(self.staff)
        self.assertContains(self.client.get("/alerts/"), "Cleaning requested")
        self.assertEqual(self.client.get("/alerts/?tab=mail").status_code, 403)
        self.assertEqual(
            self.client.post("/alerts/", {"read": manager_alert.pk}).status_code, 404
        )
        result = self.client.post("/alerts/", {"read": staff_alert.pk}, follow=True)
        self.assertContains(result, staff_alert.event.request.reference)
        self.assertEqual(self.client.get("/alerts/").context["unread"], 0)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get("/alerts/").context["unread"], 1)

    @override_settings(
        ALERT_EMAIL=True,
        EMAIL_HOST="test",
        DEFAULT_FROM_EMAIL="test@example.org",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_mail(self):
        from .models import Alert
        from .notifications import process
        from django.core import mail

        self.staff.email = "staff@example.org"
        self.staff.save()
        self.submit(1)
        self.submit(2)
        self.assertEqual(process(), 1)
        self.assertEqual(process(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("Test", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, [self.staff.email])
        self.assertEqual(Alert.objects.get(recipient=self.manager).state, "no address")
        self.client.force_login(self.manager)
        self.assertContains(self.client.get("/alerts/?tab=mail"), "Preview email")

    @override_settings(
        ALERT_EMAIL=True, EMAIL_HOST="test", DEFAULT_FROM_EMAIL="test@example.org"
    )
    def test_retry_and_cancel(self):
        from .models import Alert
        from .notifications import process
        from unittest.mock import patch
        from django.utils import timezone

        self.staff.email = "staff@example.org"
        self.staff.save()
        self.submit(1)
        with patch("feedback.notifications.send_mail", side_effect=TimeoutError()):
            for i in range(3):
                Alert.objects.update(next_try=timezone.now())
                process()
        a = Alert.objects.get()
        self.assertEqual(a.state, "failed")
        self.assertEqual(a.attempts, 3)
        self.client.force_login(self.manager)
        self.client.post("/alerts/?tab=mail", {"retry": a.pk})
        self.client.force_login(self.staff)
        self.action(a.event.request, "start")
        process()
        a.refresh_from_db()
        self.assertEqual(a.state, "skipped")

    def test_alert_escalation_once(self):
        from .models import Alert
        from .dispatch import escalate
        from datetime import timedelta
        from django.utils import timezone

        self.submit(1)
        for _ in range(2):
            escalate(timezone.now() + timedelta(hours=1))
        self.assertEqual(
            Alert.objects.filter(
                recipient=self.manager, title="Resolution overdue"
            ).count(),
            1,
        )

    def test_worker_status(self):
        from django.core.management import call_command
        from io import StringIO

        self.client.force_login(self.manager)
        self.assertContains(
            self.client.get("/alerts/?tab=mail"), "Worker has never run"
        )
        call_command("process_alerts", stdout=StringIO())
        self.assertContains(self.client.get("/alerts/?tab=mail"), "Last run completed")

    def completed_visit(self):
        self.submit(1)
        task = Request.objects.get()
        self.client.force_login(self.staff)
        self.action(task, "start")
        self.action(task, "resolve")
        self.client.force_login(self.manager)
        return task, reverse("inspect_work", args=[task.public_id])

    def test_quality_permissions(self):
        task, url = self.completed_visit()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/quality/").status_code, 403)
        self.assertEqual(
            self.client.post(url, {"cycle": 1, "decision": "verify"}).status_code, 403
        )
        self.client.force_login(self.manager)
        self.assertContains(self.client.get("/quality/"), "Test resolution")
        self.client.post(url, {"cycle": 1, "decision": "return", "note": "   "})
        self.assertFalse(task.checks.exists())
        self.client.post(url, {"cycle": 1, "decision": "verify"})
        self.assertContains(self.client.get("/quality/?tab=verified"), task.reference)
        self.assertEqual(
            self.client.post(url, {"cycle": 1, "decision": "verify"}).status_code, 409
        )
        self.assertEqual(task.checks.count(), 1)

    def test_repeat_visit(self):
        from .models import Alert
        from .dispatch import escalate
        from django.utils import timezone
        from datetime import timedelta

        task, url = self.completed_visit()
        Request.objects.update(
            created_at=timezone.now() - timedelta(days=2), escalated_at=timezone.now()
        )
        task.photos.create(stage="after", image=b"first")
        self.client.post(
            url, {"cycle": 1, "decision": "return", "note": "Clean floor again"}
        )
        task.refresh_from_db()
        self.assertEqual(task.cycle, 2)
        self.assertIsNone(task.escalated_at)
        self.assertEqual(escalate(timezone.now()), 0)
        self.assertEqual(task.status, "new")
        self.assertTrue(
            Alert.objects.filter(
                recipient=self.staff, title="Repeat cleaning requested"
            ).exists()
        )
        self.assertContains(
            self.client.get("/quality/?tab=returned"), "Clean floor again"
        )
        self.client.force_login(self.staff)
        self.assertContains(self.client.get("/"), "Clean floor again")
        self.assertEqual(
            self.client.post(
                reverse("action", args=[task.public_id]),
                {"operation": "start", "cycle": 1},
            ).status_code,
            409,
        )
        self.action(task, "start")
        task.photos.create(stage="after", cycle=2, image=b"second")
        self.action(task, "resolve")
        photo = reverse("photo", args=[task.public_id, "after"])
        self.assertEqual(self.client.get(photo).content, b"second")
        self.assertEqual(self.client.get(photo + "?cycle=1").status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(photo + "?cycle=1").content, b"first")
        self.assertEqual(
            self.client.post(url, {"cycle": 1, "decision": "verify"}).status_code, 409
        )
        self.assertContains(self.client.get("/quality/"), "Visit 2")
        self.client.post(url, {"cycle": 2, "decision": "verify"})
        self.assertEqual(task.checks.count(), 2)
        self.assertEqual(Rating.objects.count(), 1)

    def test_performance_report(self):
        task, url = self.completed_visit()
        self.assertEqual(self.client.get("/performance/").context["total"], 1)
        self.client.post(url, {"cycle": 1, "decision": "return", "note": "Repeat"})
        task.refresh_from_db()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/performance/").status_code, 403)
        self.action(task, "start")
        self.action(task, "resolve")
        self.client.force_login(self.manager)
        self.client.post(url, {"cycle": 2, "decision": "verify"})
        result = self.client.get("/performance/?days=30")
        self.assertEqual(result.context["total"], 2)
        self.assertEqual(result.context["met"], 2)

    def test_required_visit_photos(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        config = reverse("configure", args=[self.location.public_id])
        self.client.force_login(self.manager)
        self.client.post(config, {"photo_policy": "required"})
        self.submit(1)
        task = Request.objects.get()
        self.client.force_login(self.staff)
        self.action(task, "start")
        task.refresh_from_db()
        self.assertEqual(task.status, "new")
        self.assertContains(self.client.get("/"), "Before photo (required)")
        photo = io.BytesIO()
        Image.new("RGB", (32, 32)).save(photo, "PNG")
        for op in ("start", "resolve"):
            self.client.post(reverse("action", args=[task.public_id]), {
                "operation": op, "photo": SimpleUploadedFile("test.png", photo.getvalue())})
            if op == "start":
                self.client.force_login(self.manager)
                self.client.post(config, {"photo_policy":"optional"})
                self.client.force_login(self.staff)
                self.action(task, "resolve")
                task.refresh_from_db()
                self.assertEqual(task.status, "active")
        self.client.force_login(self.manager)
        self.assertContains(self.client.get("/quality/"), "Compare before and after")
        url = reverse("inspect_work", args=[task.public_id])
        self.client.post(url, {"cycle":1,"decision":"verify"})
        self.assertFalse(task.checks.exists())
        self.client.post(url, {"cycle":1,"decision":"verify","compared":"yes"})
        self.assertTrue(task.checks.get().require_photos)
        self.assertContains(self.client.get("/quality/?tab=verified"), "Compare before and after")

    def test_photo_policy_access(self):
        self.client.force_login(self.staff)
        url = reverse("configure", args=[self.location.public_id])
        self.assertEqual(self.client.post(url, {"photo_policy":"required"}).status_code,403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(url, {"photo_policy":"other"}).status_code,400)
