from django.test import TestCase, override_settings
from django.contrib.auth.models import User, Group
from django.utils import timezone
from datetime import timedelta
from .models import Hospital, Membership, Location, Rating, Request, Alert
from .insights import analyse
from .access import rank


@override_settings(
    SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False
)
class GroupTests(TestCase):
    def setUp(self):
        self.it = User.objects.create_superuser("it")
        self.a = Hospital.objects.get(pk=1)
        self.b = Hospital.objects.create(name="West")
        self.loc = Location.objects.create(name="West Lobby", hospital=self.b)
        self.local = Location.objects.create(name="East Lobby")
        self.client.force_login(self.it)
        self.client.post("/switch/", {"hospital": self.b.pk})

    def create(self, username, role):
        response = self.client.post(
            "/team/",
            {
                "username": username,
                "position": role,
                "password1": "Demo-test-963!",
                "password2": "Demo-test-963!",
            },
        )
        self.assertEqual(response.status_code, 302)
        u = User.objects.get(username=username)
        self.assertEqual(rank(u), role)
        self.assertEqual(u.membership.hospital, self.b)
        self.client.force_login(u)
        return u

    def test_chain(self):
        head = self.create("h001", "Head")
        self.assertContains(self.client.get("/team/"), "New account")
        m = self.create("m001", "Manager")
        self.assertEqual(self.client.get("/ratings/").status_code, 403)
        self.client.post(
            "/team/",
            {
                "username": "rogue",
                "password1": "Demo-test-963!",
                "password2": "Demo-test-963!",
                "position": "Head",
            },
        )
        self.assertFalse(User.objects.filter(username="rogue").exists())
        s = self.create("s001", "Staff")
        self.assertEqual(self.client.get("/team/").status_code, 403)
        self.assertEqual(self.client.post("/switch/", {"hospital": 1}).status_code, 403)
        self.client.logout()
        self.assertEqual(
            self.client.post(
                "/login/manager/", {"username": "s001", "password": "Demo-test-963!"}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                "/login/staff/", {"username": "s001", "password": "Demo-test-963!"}
            ).status_code,
            302,
        )
        self.client.logout()
        self.assertEqual(
            self.client.post(
                "/login/manager/", {"username": "m001", "password": "Demo-test-963!"}
            ).status_code,
            302,
        )

    def rate(self, loc, score):
        path = f"/rate/{loc.public_id}/"
        token = self.client.get(path).context["token"]
        self.assertEqual(
            self.client.post(path, {"token": token, "score": score}).status_code, 302
        )

    def test_scope(self):
        m = self.create("m002", "Manager")
        self.rate(self.local, 2)
        self.rate(self.loc, 2)
        self.assertEqual(Alert.objects.filter(recipient=m).count(), 1)
        self.assertNotContains(self.client.get("/"), "East Lobby")
        for path in [
            "/insights/",
            "/locations/",
            "/quality/",
            "/reports.csv",
            "/performance/",
            "/alerts/?tab=mail",
        ]:
            self.assertNotContains(self.client.get(path), "East Lobby")
        task = Request.objects.get(rating__location=self.local)
        self.assertEqual(
            self.client.post(
                f"/requests/{task.public_id}/action/", {"operation": "start"}
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/locations/{self.local.public_id}/poster/").status_code,
            404,
        )

    def test_scale(self):
        self.assertContains(self.client.get("/ratings/"), "Save rating scale")
        values = {"enabled": ["0", "1", "2", "3"]}
        for i, face in enumerate("😡😞😐😊"):
            values.update(
                {
                    f"face{i}": face,
                    f"label{i}": f"Level {i}",
                    f"route{i}": str([1, 1, 2, 3][i]),
                }
            )
        self.client.post("/ratings/", values)
        self.rate(self.loc, 2)
        self.rate(self.loc, 3)
        self.rate(self.loc, 4)
        self.assertEqual(
            Rating.objects.get(selected_label="Level 1").service_request.queue, "staff"
        )
        self.assertEqual(
            Rating.objects.get(selected_label="Level 2").service_request.queue,
            "manager",
        )
        self.assertEqual(Request.objects.count(), 2)
        self.assertContains(
            self.client.get("/rate/" + str(self.loc.public_id) + "/"), "Level 3"
        )

    def test_forecast(self):
        now = timezone.localtime().replace(hour=10, minute=30)
        rows = [
            (1, now - timedelta(days=i, minutes=j), 1)
            for i in [6, 13, 20, 27]
            for j in [1, 2]
        ]
        rows.append((1, now - timedelta(days=6) + timedelta(minutes=10), 3))
        report = analyse(rows, [(1, now - timedelta(days=6))], now.date())
        self.assertEqual(report["change"], -100)
        self.assertEqual(report["forecast"]["expected"], 2)
        self.assertIsNone(analyse([], [], now.date())["forecast"])
