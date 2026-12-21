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

    def test_group_comparison(self):
        self.rate(self.local, 1)
        self.rate(self.loc, 3)
        self.rate(self.loc, 3)
        Rating.objects.update(created_at=timezone.now() - timedelta(days=2))
        self.rate(self.local, 3)
        Rating.objects.filter(location=self.local, score=3).update(
            created_at=timezone.now() - timedelta(days=9)
        )
        Request.objects.update(created_at=timezone.now() - timedelta(hours=2))
        report = self.client.get("/group/")
        self.assertEqual(report.context["totals"]["share"], 33.3)
        self.assertEqual(report.context["rows"][0]["delta"], 100)
        self.assertEqual(report.context["totals"]["late"], 1)
        self.assertContains(report, "Compare locations")
        drill = self.client.post(
            "/switch/", {"hospital": self.a.pk, "compare": "14"}, follow=True
        )
        self.assertContains(drill, "East Lobby")
        self.assertNotContains(drill, "West Lobby")
        self.assertEqual(drill.context["days"], 14)
        self.assertContains(
            self.client.get("/group/?days=14&format=csv"), "Main Hospital"
        )
        self.assertEqual(
            self.client.get("/group/?days=14").context["totals"]["total"], 4
        )

    def test_group_access_and_empty(self):
        self.assertIsNone(self.client.get("/group/").context["totals"]["share"])
        self.create("m100", "Manager")
        for url in ["/group/", "/group/?format=csv"]:
            self.assertEqual(self.client.get(url).status_code, 403)
        for url in ["/compare/", "/compare/?format=csv"]:
            self.assertContains(self.client.get(url), "West Lobby")
            self.assertNotContains(self.client.get(url), "East Lobby")
        self.create("s100", "Staff")
        self.assertEqual(self.client.get("/compare/").status_code, 403)
        self.assertEqual(self.client.get("/compare/?format=csv").status_code, 403)

    def test_comparison_csv(self):
        self.loc.name = "=example"
        self.loc.save()
        self.assertContains(self.client.get("/compare/?format=csv"), "'=example")

    def submit_issues(self, location, score, kinds):
        path = f"/rate/{location.public_id}/"
        token = self.client.get(path).context["token"]
        return self.client.post(path, {"token": token, "score": score, "issue": kinds})

    def test_issues_and_routes(self):
        path = f"/rate/{self.loc.public_id}/"
        self.assertContains(self.client.get(path + "?lang=ml"), "ദുർഗന്ധം")
        self.assertContains(self.client.get(path + "?lang=hi"), "बदबू")
        self.assertEqual(
            self.submit_issues(self.loc, 1, ["floor", "bin", "floor"]).status_code, 302
        )
        self.assertEqual(Request.objects.get().queue, "staff")
        self.assertEqual(Rating.objects.get().issues.count(), 2)
        self.submit_issues(self.loc, 2, ["odour"])
        self.assertEqual(Request.objects.get(rating__score=2).queue, "manager")
        self.submit_issues(self.loc, 3, ["odour"])
        self.assertFalse(Rating.objects.get(score=3).issues.exists())
        self.assertEqual(self.submit_issues(self.loc, 1, ["invalid"]).status_code, 200)
        self.assertEqual(Rating.objects.count(), 3)
        self.assertContains(self.client.get("/reports.csv"), "Full bin")
        self.assertEqual(
            self.client.get("/?issue=bin").context["page"].paginator.count, 1
        )

    def test_issue_statistics(self):
        self.submit_issues(self.loc, 1, ["floor", "bin"])
        Rating.objects.update(created_at=timezone.now() - timedelta(days=8))
        self.submit_issues(self.loc, 1, ["floor", "bin"])
        self.submit_issues(self.loc, 2, ["floor"])
        self.rate(self.loc, 2)
        self.submit_issues(self.local, 1, ["floor"])
        self.create("m170", "Manager")
        report = self.client.get("/issues/")
        self.assertNotContains(report, "East Lobby")
        self.assertEqual(report.context["total"], 3)
        self.assertEqual(report.context["untagged"], 1)
        self.assertEqual(report.context["pairs"][0]["n"], 2)
        self.assertEqual(report.context["breakdown"][0]["delta"], 1)
        self.assertEqual(self.client.get("/issues/?days=14").context["total"], 4)
        self.create("s170", "Staff")
        self.assertEqual(self.client.get("/issues/").status_code, 403)
        self.assertContains(self.client.get("/?issue=floor"), "Dirty floor")

    def test_round_schedule(self):
        from .models import CleaningRound

        tomorrow = timezone.localdate() + timedelta(days=1)
        values = dict(
            location=self.loc.pk,
            start=tomorrow,
            end=tomorrow + timedelta(days=7),
            clock="09:30",
            days=[tomorrow.weekday()],
            minutes=30,
            instructions="Check supplies",
        )
        self.assertContains(self.client.get("/rounds/"), "Schedule a round")
        self.assertEqual(self.client.post("/rounds/", values).status_code, 302)
        self.assertEqual(CleaningRound.objects.count(), 2)
        self.assertContains(
            self.client.post("/rounds/", values), "No visits were added"
        )
        self.assertEqual(CleaningRound.objects.count(), 2)
        self.assertContains(
            self.client.get("/rounds/?view=next&format=csv"), "Check supplies"
        )
        r = CleaningRound.objects.first()
        self.assertEqual(
            self.client.post(f"/rounds/{r.pk}/", {"action": "finish"}).status_code, 409
        )
        self.client.post(f"/rounds/{r.pk}/", {"action": "cancel", "series": "1"})
        self.assertEqual(CleaningRound.objects.filter(cancelled=None).count(), 0)
        self.assertEqual(Rating.objects.count(), 0)

    def test_round_access(self):
        from .models import CleaningRound

        self.create("manager18", "Manager")
        staff = self.create("staff18", "Staff")
        now = timezone.now()

        def make(loc, mins, worker=None):
            return CleaningRound.objects.create(
                location=loc,
                starts=now - timedelta(minutes=mins + 30),
                due=now - timedelta(minutes=mins),
                assigned=worker,
            )

        hidden = make(self.local, 5)
        blocked = make(self.loc, 6, self.it)
        shared = make(self.loc, 7)
        missed = make(self.loc, 1500)
        current = make(self.loc, -10, staff)
        self.assertEqual(current.state(now), "Due now")
        self.assertEqual(missed.state(now), "Missed")
        self.assertNotContains(self.client.get("/rounds/?view=open"), "East Lobby")
        self.assertNotContains(self.client.get("/rounds/"), "Schedule a round")
        self.assertEqual(self.client.post("/rounds/", {}).status_code, 403)
        self.assertEqual(self.client.get("/rounds/?format=csv").status_code, 403)
        for r, expected in [
            (hidden, 404),
            (blocked, 403),
            (missed, 409),
            (shared, 302),
            (shared, 409),
            (current, 302),
        ]:
            self.assertEqual(
                self.client.post(
                    f"/rounds/{r.pk}/", {"action": "finish", "note": "Done"}
                ).status_code,
                expected,
            )
        shared.refresh_from_db()
        self.assertEqual(shared.cleaner, staff)
        self.assertEqual(shared.state(now), "Late")
        self.assertEqual(Request.objects.count(), 0)

    def test_weekly_outlook_and_draft(self):
        now = timezone.localtime().replace(hour=10, minute=0)
        rows = [
            (1, now - timedelta(days=i), 1) for i in [6, 13, 20, 27] for _ in range(2)
        ]
        rows += [
            (1, now.replace(hour=14) - timedelta(days=i), 1)
            for i in [6, 13, 20, 27]
            for _ in range(2)
        ]
        rows += [(1, now, 1)] * 10
        week = analyse(rows, [], now.date())["week"]
        self.assertEqual(len(week), 7)
        self.assertEqual(
            [c["hour"] for c in week[0]["cells"] if c["peak"]], ["10", "14"]
        )
        self.assertEqual(week[0]["cells"][5]["expected"], 2)
        self.assertFalse(any(d["ready"] for d in week[1:]))
        args = {
            "day": week[0]["day"].isoformat(),
            "hour": "10",
            "site": self.loc.public_id,
        }
        draft = self.client.get("/rounds/", args)
        self.assertContains(draft, "Draft from Insights")
        self.assertEqual(draft.context["form"].initial["location"], self.loc)
        self.assertEqual(draft.context["form"].initial["end"], week[0]["day"])
        args["site"] = self.local.public_id
        self.assertIsNone(
            self.client.get("/rounds/", args).context["form"].initial["location"]
        )

    def test_scheduled_impact_and_intervening_visits(self):
        from .models import CleaningRound

        t = timezone.now() - timedelta(days=1)
        points = [(1, t - timedelta(minutes=10), 1), (1, t + timedelta(minutes=10), 3)]
        result = analyse(points, [], timezone.localdate(), [(1, t)])
        self.assertEqual(result["details"][1]["change"], -100)
        self.assertEqual(result["details"][0]["pairs"], 0)
        self.assertEqual(
            analyse(
                points, [(1, t)], timezone.localdate(), [(1, t + timedelta(minutes=2))]
            )["pairs"],
            0,
        )
        for loc in [self.loc, self.local]:
            CleaningRound.objects.create(
                location=loc,
                starts=t - timedelta(minutes=20),
                due=t + timedelta(minutes=10),
                completed=t,
            )
        for _, stamp, score in points:
            self.rate(self.loc, score)
            Rating.objects.filter(location=self.loc, score=score).update(
                created_at=stamp
            )
        report = self.client.get("/insights/")
        self.assertContains(report, "Seven-day outlook")
        self.assertEqual(report.context["details"][1]["visits"], 1)
        self.assertEqual(report.context["details"][1]["change"], -100)

    def test_peak_coverage(self):
        from .models import CleaningRound

        now = timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0)
        for days in [6, 13, 20, 27]:
            for _ in range(2):
                self.rate(self.loc, 1)
                Rating.objects.filter(pk=Rating.objects.latest("pk").pk).update(
                    created_at=now - timedelta(days=days)
                )

        def report():
            return self.client.get("/insights/").context["coverage"]

        def book(loc, hours):
            t = now + timedelta(days=1, hours=hours)
            return CleaningRound.objects.create(
                location=loc, starts=t, due=t + timedelta(minutes=30)
            )

        book(self.local, 0)
        book(self.loc, 2)
        self.assertEqual(report()["gaps"][0]["count"], 8)
        first = book(self.loc, 0)
        self.assertEqual(len(report()["shared"]), 1)
        second = book(self.loc, 1)
        second.assigned = self.it
        second.save()
        result = report()
        self.assertEqual(len(result["assigned"]), 1)
        self.assertEqual(len(result["booked"]), 1)
        self.assertFalse(result["gaps"])
        CleaningRound.objects.filter(pk__in=[first.pk, second.pk]).update(
            cancelled=timezone.now()
        )
        self.assertEqual(len(report()["gaps"]), 1)
        self.loc.active = False
        self.loc.save()
        self.assertFalse(report()["gaps"])

    def test_checklist_and_repeat_visit(self):
        from django.urls import reverse

        config = reverse("configure", args=[self.loc.public_id])
        self.client.post(config, {"checklist": "Soap\nsoap"})
        self.loc.refresh_from_db()
        self.assertEqual(self.loc.checklist, [])
        self.client.post(config, {"checklist": "Soap\nFloor"})
        self.rate(self.loc, 1)
        task = Request.objects.get()
        url = reverse("action", args=[task.public_id])
        self.client.post(url, {"operation": "start"})
        self.assertContains(self.client.get("/"), 'value="Soap"')
        resolve = {"operation": "resolve", "checked": ["Soap"]}
        self.assertEqual(self.client.post(url, resolve).status_code, 409)
        resolve["checked"].append("Floor")
        self.assertEqual(self.client.post(url, resolve).status_code, 302)
        self.client.post(config, {"checklist": "Bins"})
        self.assertContains(self.client.get("/quality/"), "✓ Soap")
        self.client.post(
            reverse("inspect_work", args=[task.public_id]),
            {"decision": "return", "cycle": "1", "note": "Repeat"},
        )
        task.refresh_from_db()
        self.assertEqual(task.completed_tasks, [])
        self.assertEqual(task.checks.get().completed_tasks, ["Soap", "Floor"])

    def test_round_checklist(self):
        from .models import CleaningRound

        self.loc.checklist = ["Bins"]
        self.loc.save()
        now = timezone.now()
        visit = CleaningRound.objects.create(
            location=self.loc,
            starts=now - timedelta(minutes=10),
            due=now + timedelta(minutes=10),
        )
        self.create("s21", "Staff")
        self.assertEqual(
            self.client.post(
                f"/locations/{self.loc.public_id}/configure/", {"checklist": ""}
            ).status_code,
            403,
        )
        url = f"/rounds/{visit.pk}/"
        self.assertEqual(
            self.client.post(url, {"action": "finish", "checked": "Old"}).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(url, {"action": "finish", "checked": "Bins"}).status_code,
            302,
        )
        self.assertContains(self.client.get("/rounds/?view=history"), "✓ Bins")

    def test_round_review(self):
        from .models import CleaningRound

        t = timezone.now()
        visit = CleaningRound.objects.create(
            location=self.loc,
            starts=t - timedelta(minutes=30),
            due=t,
            completed=t,
            completed_tasks=["Soap"],
        )
        url = f"/rounds/{visit.pk}/"
        inspect = "/rounds/?view=inspect"
        self.assertContains(self.client.get(inspect), "✓ Soap")
        self.client.post(url, {"action": "repeat", "review_note": " "})
        self.assertEqual(CleaningRound.objects.count(), 1)
        self.client.post(url, {"action": "repeat", "review_note": "Refill soap"})
        child = CleaningRound.objects.get(original=visit)
        self.assertEqual(child.instructions, "Refill soap")
        self.assertIsNone(child.assigned)
        self.assertEqual(child.due - child.starts, timedelta(minutes=30))
        self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 409)
        follow = f"/rounds/{child.pk}/"
        self.assertEqual(
            self.client.post(follow, {"action": "approve"}).status_code, 409
        )
        self.client.post(follow, {"action": "finish"})
        self.client.post(follow, {"action": "approve"})
        self.assertNotContains(self.client.get(inspect), "Refill soap")
        report = self.client.get("/rounds/?view=history&format=csv")
        self.assertContains(report, "Repeat requested")
        self.assertContains(report, "Approved")
        self.assertContains(
            self.client.get("/rounds/?view=history"), f"Follow-up #{child.pk}"
        )

    def test_review_boundaries(self):
        from .models import CleaningRound

        t = timezone.now()
        visit = CleaningRound.objects.create(
            location=self.loc, starts=t - timedelta(minutes=30), due=t, completed=t
        )
        url = f"/rounds/{visit.pk}/"
        self.client.post("/switch/", {"hospital": self.a.pk})
        self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 404)
        self.client.post("/switch/", {"hospital": self.b.pk})
        self.create("worker22", "Staff")
        self.assertEqual(self.client.get("/rounds/?view=inspect").status_code, 403)
        self.assertEqual(
            self.client.post(
                url, {"action": "repeat", "review_note": "Clean again"}
            ).status_code,
            403,
        )
        self.assertNotContains(
            self.client.get("/rounds/?view=history"), "Request repeat"
        )

    def test_inspection_outcomes(self):
        from .models import CleaningRound, Inspection

        t = timezone.now() - timedelta(hours=2)

        def make(place, when, **kwargs):
            return CleaningRound.objects.create(
                location=place,
                starts=when - timedelta(minutes=15),
                due=when + timedelta(minutes=15),
                completed=when,
                **kwargs,
            )

        first = make(self.loc, t, reviewed=t, repeat_required=True)
        make(self.loc, t + timedelta(minutes=10), original=first, reviewed=t)
        make(self.loc, t - timedelta(days=29))
        make(self.local, t)
        self.rate(self.loc, 1)
        task = Request.objects.get()
        Inspection.objects.create(
            request=task,
            reviewer=self.it,
            cycle=1,
            passed=True,
            deadline=t,
            completed=t,
        )
        report = self.client.get("/outcomes/?days=7")
        total = report.context["total"]
        self.assertEqual(
            (total["rate"], total["reviewed"], total["waiting"], total["repeats"]),
            (50, 3, 1, 1),
        )
        self.assertNotContains(report, "East Lobby")
        self.assertEqual(
            self.client.get("/outcomes/?kind=rounds").context["total"]["rate"], 0
        )
        self.assertContains(
            self.client.get("/outcomes/?kind=requests&format=csv"), "100.0"
        )
        self.create("staff23", "Staff")
        self.assertEqual(self.client.get("/outcomes/?format=csv").status_code, 403)

    def test_review_deadline(self):
        from .models import CleaningRound

        t = timezone.now() - timedelta(minutes=90)
        for n in [0, 80]:
            at = t + timedelta(minutes=n)
            CleaningRound.objects.create(
                location=self.loc,
                starts=at - timedelta(minutes=15),
                due=at,
                completed=at,
            )
        self.rate(self.loc, 1)
        Request.objects.update(status="done", resolved_at=t - timedelta(hours=1))
        page = self.client.get("/outcomes/?late=1")
        self.assertEqual(page.context["total"]["overdue"], 2)
        items = list(page.context["pending"])
        self.assertEqual([r["source"] for r in items], ["Complaint", "Round"])
        self.assertEqual(
            self.client.get(items[1]["url"]).context["page"].paginator.count, 1
        )
        self.assertContains(self.client.get(items[0]["url"]), "Quality checks")
        for hospital, value in [(self.a.pk, 120), (self.b.pk, 0), (self.b.pk, 1441)]:
            self.assertEqual(
                self.client.post(
                    "/outcomes/", {"hospital": hospital, "minutes": value}
                ).status_code,
                400,
            )
        self.client.post("/outcomes/", {"hospital": self.b.pk, "minutes": 120})
        self.assertEqual(self.client.get("/outcomes/").context["total"]["overdue"], 1)
        self.a.refresh_from_db()
        self.assertEqual(self.a.inspection_minutes, 60)
        self.create("staff24", "Staff")
        self.assertEqual(
            self.client.post(
                "/outcomes/", {"hospital": self.b.pk, "minutes": 10}
            ).status_code,
            403,
        )

    @override_settings(ALERT_EMAIL=True, INSPECTION_DIGEST=True,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_daily_inspection_digest(self):
        from django.core import mail
        from django.core.management import call_command
        from .models import CleaningRound,ReviewDigest
        from io import StringIO
        self.it.email="it@example.com"
        self.it.save()
        t=timezone.now()-timedelta(hours=2)
        self.rate(self.loc,1)
        Request.objects.update(status="done",resolved_at=t)
        visit=CleaningRound.objects.create(location=self.loc,starts=t-timedelta(minutes=15),due=t,completed=t,note="private note")
        url="/inspection-reminders/"
        self.assertEqual(self.client.get(url).json(),dict(hospital=self.b.pk,complaints=1,rounds=1))
        self.client.post("/switch/",{"hospital":self.a.pk})
        self.assertEqual(self.client.get(url).json()["rounds"],0)
        outside=User.objects.create_user("outside25",email="outside@example.com")
        outside.groups.add(Group.objects.get_or_create(name="Housekeeping Managers")[0])
        self.client.post("/switch/",{"hospital":self.b.pk})
        other=self.create("other25","Manager")
        other.email="local@example.com"
        other.save()
        self.assertEqual(self.client.get(url).json()["complaints"],1)
        self.create("employee25","Staff")
        self.assertEqual(self.client.get(url).status_code,403)
        call_command("inspection_digest","--dry-run",stdout=StringIO())
        self.assertFalse(ReviewDigest.objects.exists())
        for _ in range(2):
            call_command("inspection_digest",stdout=StringIO())
        self.assertEqual(len(mail.outbox),2)
        self.assertNotIn("private note",mail.outbox[0].body)
        self.assertEqual(ReviewDigest.objects.filter(accepted__isnull=False).count(),2)
        visit.reviewed=timezone.now()
        visit.save()
        Request.objects.update(verified_at=timezone.now())
        self.client.force_login(other)
        self.assertEqual(self.client.get(url).json()["complaints"],0)
        self.assertEqual(self.client.get(url).json()["rounds"],0)

    @override_settings(ALERT_EMAIL=True, INSPECTION_DIGEST=True)
    def test_digest_log(self):
        from unittest.mock import patch
        from smtplib import SMTPAuthenticationError, SMTPServerDisconnected
        from django.core.management import call_command, CommandError
        from .models import ReviewDigest
        from io import StringIO
        self.it.email="old@example.com"
        self.it.save()
        self.rate(self.loc,1)
        Request.objects.update(status="done",resolved_at=timezone.now()-timedelta(hours=2))
        for error, status in [(SMTPAuthenticationError(535,b"private text"),"Failed"),
                              (SMTPServerDisconnected("private text"),"Uncertain")]:
            with patch("feedback.management.commands.inspection_digest.send_mail",side_effect=error):
                with self.assertRaises(CommandError):
                    call_command("inspection_digest",stdout=StringIO(),stderr=StringIO())
            report=self.client.get("/digests/?state="+status)
            self.assertContains(report,"old@example.com")
            self.assertNotContains(report,"private text")
            self.assertContains(report,"Complaint visits overdue: 1")
            self.assertEqual(report.context["counts"][status],1)
            ReviewDigest.objects.all().delete()
        call_command("inspection_digest",stdout=StringIO())
        self.it.email="new@example.com"
        self.it.save()
        self.assertContains(self.client.get("/digests/?state=Accepted"),"old@example.com")
        self.client.post("/switch/",{"hospital":self.a.pk})
        self.assertNotContains(self.client.get("/digests/"),"old@example.com")
        self.client.post("/switch/",{"hospital":self.b.pk})
        self.create("manager26","Manager")
        self.assertEqual(self.client.get("/digests/").status_code,403)

    def test_shift_handover(self):
        from .models import Handover, CleaningRound
        t = timezone.now()
        CleaningRound.objects.create(location=self.loc, starts=t-timedelta(minutes=60), due=t-timedelta(minutes=5))
        self.rate(self.loc, 1)
        self.rate(self.loc, 2)
        self.rate(self.local, 1)
        path = "/handover/"
        result = self.client.get(path)
        self.assertEqual([result.context[k] for k in ["tasks","rounds","overdue"]], [1,1,1])
        self.assertNotContains(result, "East Lobby")
        self.client.post(path, {"hospital":self.b.pk,"note":"Check supplies"})
        note = Handover.objects.get()
        payload = {"hospital":self.b.pk,"ack":note.pk}
        self.assertEqual(self.client.post(path,payload).status_code,409)
        self.client.post("/switch/",{"hospital":self.a.pk})
        self.assertNotContains(self.client.get(path),"Check supplies")
        self.assertEqual(self.client.post(path,payload).status_code,409)
        self.assertEqual(self.client.post(path,dict(payload,hospital=self.a.pk)).status_code,409)
        self.client.post("/switch/",{"hospital":self.b.pk})
        staff = self.create("s27","Staff")
        self.assertContains(self.client.get(path),"Check supplies")
        self.assertEqual(self.client.post(path,payload).status_code,302)
        self.assertEqual(self.client.post(path,payload).status_code,409)
        self.assertContains(self.client.get(path+"?tab=received"),"Received by s27")
        note.refresh_from_db()
        self.assertEqual(note.received_by, staff)
        self.assertEqual(self.client.post(path,{"hospital":self.b.pk,"note":" "}).status_code,400)

    @override_settings(ALERT_EMAIL=True, EMAIL_HOST="localhost", DEFAULT_FROM_EMAIL="test@example.com")
    def test_shift_transfer(self):
        from .notifications import process
        from django.core import mail
        from django.urls import reverse
        self.rate(self.loc,1)
        task=Request.objects.get()
        def worker(name, hospital):
            u=User.objects.create_user(name,email=name+"@example.com")
            u.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
            Membership.objects.create(user=u,hospital=hospital)
            return u
        first=worker("first28",self.b)
        second=worker("second28",self.b)
        outside=worker("outside28",self.a)
        action=reverse("action",args=[task.public_id])
        self.client.force_login(first)
        self.client.post(action,{"operation":"start"})
        task.refresh_from_db()
        started=task.started_at
        due=task.due_at
        form={"hospital":self.b.pk,"owner":first.pk,"worker":second.pk,"reason":"End of shift","transfer":task.public_id,"version":task.events.latest("pk").pk}
        path="/handover/"
        self.assertEqual(self.client.post(path,form).status_code,403)
        self.client.force_login(self.it)
        self.client.post("/switch/",{"hospital":self.b.pk})
        self.assertContains(self.client.get(path),"Transfer request")
        self.assertEqual(self.client.post(path,dict(form,worker=outside.pk)).status_code,404)
        self.assertEqual(self.client.post(path,dict(form,reason=" ")).status_code,400)
        self.assertEqual(self.client.post(path,form).status_code,302)
        self.assertEqual(self.client.post(path,form).status_code,409)
        task.refresh_from_db()
        self.assertEqual((task.assigned_to,task.started_at,task.due_at,task.status),(second,started,due,"active"))
        event=task.events.get(action="Shift transfer")
        self.assertIn("End of shift",event.note)
        self.assertEqual(event.actor,self.it)
        self.assertTrue(Alert.objects.filter(event=event,recipient=second).exists())
        process()
        self.assertTrue(any(second.email in msg.to for msg in mail.outbox))
        self.client.force_login(first)
        self.assertEqual(self.client.post(action,{"operation":"resolve"}).status_code,403)
        self.client.force_login(second)
        self.assertEqual(self.client.post(action,{"operation":"resolve"}).status_code,302)

    def test_round_transfer(self):
        from .models import CleaningRound
        t = timezone.now()
        first = self.create("staff29", "Staff")
        self.client.force_login(self.it)
        self.client.post("/switch/", {"hospital": self.b.pk})
        second = self.create("staff29b", "Staff")
        visit = CleaningRound.objects.create(location=self.loc, assigned=first,
            starts=t-timedelta(minutes=45), due=t-timedelta(minutes=15))
        later = CleaningRound.objects.create(location=self.loc, assigned=first,
            starts=t+timedelta(hours=1), due=t+timedelta(hours=2), batch=visit.batch)
        path = f"/rounds/{visit.pk}/"
        form = dict(action="transfer", worker=second.pk, owner=first.pk,
                    reason="Shift ended", version=0, hospital=self.b.pk)
        self.assertEqual(self.client.post(path, form).status_code,403)
        self.client.force_login(self.it)
        self.client.post("/switch/", {"hospital": self.b.pk})
        self.assertContains(self.client.get("/handover/"),"Transfer round")
        self.assertContains(self.client.get("/rounds/?view=next"),"Transfer round")
        self.assertEqual(self.client.post(path,dict(form,reason=" ")).status_code,400)
        self.assertEqual(self.client.post(path,dict(form,worker=self.it.pk)).status_code,404)
        self.assertEqual(self.client.post(path,form).status_code,302)
        self.assertEqual(self.client.post(path,form).status_code,409)
        self.assertContains(self.client.get("/rounds/?view=open&format=csv"),"Shift ended")
        later.refresh_from_db()
        self.assertEqual(later.assigned,first)
        visit.refresh_from_db()
        self.assertEqual(visit.due,t-timedelta(minutes=15))
        self.assertEqual(visit.transfers.count(),1)
        self.client.force_login(first)
        self.assertEqual(self.client.post(path,{"action":"finish"}).status_code,403)
        self.client.force_login(second)
        self.assertContains(self.client.get("/rounds/?view=open&mine=1"),"Shift ended")
        self.assertEqual(self.client.post(path,{"action":"finish"}).status_code,302)

    def test_transfer_receipts(self):
        from .models import CleaningRound
        t = timezone.now()
        person = self.create("staff30","Staff")
        self.client.force_login(self.it)
        self.client.post("/switch/", {"hospital":self.b.pk})
        visit = CleaningRound.objects.create(location=self.loc, starts=t, due=t+timedelta(minutes=30))
        path = f"/rounds/{visit.pk}/"
        self.client.post(path,dict(action="transfer",worker=person.pk,reason="Next shift",owner=0,version=0,hospital=self.b.pk))
        transfer = visit.transfers.get()
        payload = dict(action="acknowledge",transfer_id=transfer.pk)
        url = "/round-transfer-count/"
        self.assertEqual(self.client.get(url).json()["count"],1)
        self.assertEqual(self.client.post(path,payload).status_code,403)
        self.client.post("/switch/",{"hospital":self.a.pk})
        self.assertEqual(self.client.get(url).json()["count"],0)
        self.client.force_login(person)
        self.assertContains(self.client.get("/rounds/?view=receipts"),"Acknowledge transfer")
        self.assertEqual(self.client.post(path,dict(payload,transfer_id=0)).status_code,409)
        self.assertEqual(self.client.post(path,payload).status_code,302)
        self.assertEqual(self.client.post(path,payload).status_code,409)
        self.assertEqual(self.client.get(url).json()["count"],0)
        self.assertContains(self.client.get("/rounds/?view=open"),"Received by staff30")
        visit.refresh_from_db()
        self.assertIsNone(visit.completed)
        self.assertEqual(visit.due,t+timedelta(minutes=30))

    def test_receipt_deadlines(self):
        from .models import CleaningRound
        from django.urls import reverse
        u = self.create("staff31","Staff")
        now = timezone.now()
        visit = CleaningRound.objects.create(location=self.loc, assigned=u,
            starts=now+timedelta(hours=1),due=now+timedelta(hours=2))
        transfer = visit.transfers.create(previous="Shared",incoming=u.username,
            recipient=u,reason="New shift",manager="it")
        visit.transfers.update(created=now-timedelta(minutes=25))
        path = "/rounds/?view=unconfirmed"
        count = "/round-transfer-count/"
        self.assertContains(self.client.get(path),"Receipt overdue")
        self.assertEqual(self.client.get(count).json()["overdue"],1)
        form = dict(hospital=self.b.pk,receipt_minutes=30)
        self.assertEqual(self.client.post("/rounds/",form).status_code,403)
        self.client.force_login(self.it)
        self.client.post("/switch/",{"hospital":self.b.pk})
        self.assertContains(self.client.get(path+"&format=csv"),"Receipt overdue")
        self.assertEqual(self.client.post("/rounds/",dict(form,receipt_minutes=0)).status_code,400)
        self.assertEqual(self.client.post("/rounds/",dict(form,hospital=self.a.pk)).status_code,409)
        self.assertEqual(self.client.post("/rounds/",form).status_code,302)
        self.assertEqual(self.client.get(count).json()["overdue"],0)
        self.assertEqual(self.client.get(count).json()["count"],1)
        self.a.refresh_from_db()
        self.assertEqual(self.a.receipt_minutes,15)
        visit.refresh_from_db()
        self.assertEqual(visit.due,now+timedelta(hours=2))

    def test_staged_escalations(self):
        from .dispatch import escalate
        from .notifications import STAGES
        path="/escalations/"
        config=dict(hospital=self.b.pk,staged="on",head_delay=10,it_delay=20)
        self.assertContains(self.client.post(path,dict(config,it_delay=9)),"IT Manager must follow")
        self.assertEqual(self.client.post(path,config).status_code,302)
        self.rate(self.loc,1)
        task=Request.objects.get()
        head=self.create("head32","Head")
        manager=self.create("manager32","Manager")
        self.assertEqual(self.client.post(path,config).status_code,403)
        Request.objects.filter(pk=task.pk).update(status="active")
        for i,person in enumerate([manager,head,self.it]):
            when=task.due_at+timedelta(minutes=10*i)
            self.assertEqual(escalate(when-timedelta(seconds=1)),0)
            self.assertEqual(escalate(when),1)
            self.assertEqual(escalate(when),0)
            event=task.events.get(action=STAGES[i])
            self.assertEqual(list(event.alert_set.values_list("recipient_id",flat=True)),[person.pk])
        self.assertContains(self.client.get(path),"head32")
        self.create("staff32","Staff")
        self.assertEqual(self.client.get(path).status_code,403)
        self.a.refresh_from_db()
        self.assertFalse(self.a.staged)

    def test_catchup_and_fallback(self):
        from .dispatch import escalate
        self.b.staged=True
        self.b.save()
        self.rate(self.loc,2)
        task=Request.objects.get()
        self.assertEqual(escalate(task.due_at+timedelta(hours=2)),3)
        self.assertContains(self.client.get("/escalations/"),"Management fallback")
        self.assertEqual(escalate(task.due_at+timedelta(hours=3)),0)
        Request.objects.filter(pk=task.pk).update(status="done",escalation_level=1)
        self.assertEqual(escalate(task.due_at+timedelta(hours=4)),0)

    def test_auto_reassign(self):
        from .dispatch import reassign_unattended
        from .models import Shift
        self.rate(self.loc,1)
        self.rate(self.loc,2)
        task=Request.objects.get(queue="staff")
        t=task.created_at + timedelta(minutes=10)
        def worker(name,hospital,place):
            u=User.objects.create_user(name)
            u.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
            Membership.objects.create(user=u,hospital=hospital)
            Shift.objects.create(location=place,worker=u,start=t-timedelta(hours=1),end=t+timedelta(hours=1))
            return u
        worker("outside33",self.a,self.local)
        other=Location.objects.create(hospital=self.b,name="Other")
        first=worker("first33",self.b,other)
        backup=worker("backup33",self.b,self.loc)
        task.assigned_to=first
        task.save()
        deadline=task.due_at
        self.assertEqual(reassign_unattended(t),0)
        form=dict(hospital=self.b.pk,auto_reassign="on",unattended_minutes=10)
        self.assertEqual(self.client.post("/escalations/",form).status_code,302)
        self.assertEqual(reassign_unattended(t-timedelta(seconds=1)),0)
        self.assertEqual(reassign_unattended(t),1)
        self.assertEqual(reassign_unattended(t),0)
        task.refresh_from_db()
        self.assertEqual(task.assigned_to,backup)
        self.assertEqual(task.due_at,deadline)
        self.assertTrue(Alert.objects.filter(recipient=backup,event__action="Automatic reassignment").exists())
        self.assertContains(self.client.get("/escalations/"),"backup33")
        self.assertIsNone(Request.objects.get(queue="manager").reassigned_at)
        self.client.force_login(backup)
        self.assertEqual(self.client.post("/escalations/",form).status_code,403)

    def test_unattended_fallback(self):
        from .dispatch import reassign_unattended
        self.b.auto_reassign=True
        self.b.save()
        self.rate(self.loc,1)
        task=Request.objects.get()
        task.assigned_to=self.it
        task.waiting_since=timezone.now()
        task.save()
        now=task.waiting_since+timedelta(minutes=10)
        self.assertEqual(reassign_unattended(now-timedelta(minutes=1)),0)
        Request.objects.update(status="active")
        self.assertEqual(reassign_unattended(now),0)
        Request.objects.update(status="new")
        self.assertEqual(reassign_unattended(now),1)
        task.refresh_from_db()
        self.assertIsNone(task.assigned_to)
        self.assertTrue(Alert.objects.filter(recipient=self.it,event__action="No backup available").exists())
        self.assertEqual(reassign_unattended(now+timedelta(hours=2)),0)

    def test_workload_balancing(self):
        from .models import Shift, CleaningRound
        from .workload import workload, choose_backup
        from .dispatch import reassign_unattended
        now=timezone.now()
        self.rate(self.loc,1)
        task=Request.objects.get()
        def cover(name):
            person=User.objects.create_user(name)
            person.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
            Membership.objects.create(user=person,hospital=self.b)
            place=Location.objects.create(name=name+" area",hospital=self.b)
            Shift.objects.create(location=place,worker=person,start=now-timedelta(hours=1),end=now+timedelta(hours=2))
            return person
        first=cover("one34")
        second=cover("two34")
        CleaningRound.objects.create(location=self.loc,starts=now-timedelta(hours=2),due=now-timedelta(hours=1),completed=now-timedelta(hours=1),cleaner=first)
        def pick():
            row=choose_backup(task,workload(self.b,now))
            return row["person"] if row else None
        self.assertEqual(pick(),second)
        visit=CleaningRound.objects.create(location=self.loc,starts=now+timedelta(minutes=15),due=now+timedelta(minutes=45),assigned=second)
        self.assertEqual(pick(),first)
        self.b.round_buffer=14
        self.assertEqual(pick(),second)
        self.b.round_buffer=15
        other=CleaningRound.objects.create(location=self.loc,starts=now-timedelta(hours=2,minutes=5),due=now-timedelta(hours=1),assigned=first)
        self.assertIsNone(pick())
        other.cancelled=now
        other.save()
        self.assertEqual(pick(),first)
        report=self.client.get("/escalations/")
        self.assertContains(report,"On-shift workload")
        self.assertEqual(report.context["available"],1)
        form=dict(hospital=self.b.pk,unattended_minutes=10,auto_reassign="on",round_buffer=121)
        self.assertEqual(self.client.post("/escalations/",form).status_code,400)
        self.client.post("/escalations/",dict(form,round_buffer=15))
        Request.objects.update(created_at=now-timedelta(minutes=20))
        self.assertEqual(reassign_unattended(now),1)
        task.refresh_from_db()
        self.assertEqual(task.assigned_to,first)
        self.assertIn("Hospital backup",task.events.get(action="Automatic reassignment").note)

    def test_whatsapp_gateway(self):
        from unittest.mock import patch
        from django.core.management import call_command
        self.rate(self.loc, 2)
        self.assertFalse(Alert.objects.exclude(wa_state="disabled").exists())
        with override_settings(WA_USERS={self.it.pk}, WA_TOKEN="test",
                               WA_GATEWAY="https://gateway.invalid/send"), patch(
                "feedback.management.commands.process_whatsapp.HTTPSConnection") as gateway:
            self.rate(self.local, 2)
            alert = Alert.objects.get(wa_state="queued")
            conn = gateway.return_value
            conn.getresponse.return_value.status = 202
            call_command("process_whatsapp")
            call_command("process_whatsapp")
            conn.request.assert_called_once()
            self.assertNotIn("East Lobby", conn.request.call_args.args[2])
            alert.refresh_from_db()
            self.assertEqual(alert.wa_state, "accepted")

    def test_whatsapp_withdrawal_and_timeout(self):
        from unittest.mock import patch
        from django.core.management import call_command
        with override_settings(WA_USERS={self.it.pk}, WA_TOKEN="test",
                               WA_GATEWAY="https://gateway.invalid/send"), patch(
                "feedback.management.commands.process_whatsapp.HTTPSConnection") as gateway:
            self.rate(self.loc, 2)
            with override_settings(WA_USERS=set()):
                call_command("process_whatsapp")
            gateway.assert_not_called()
            self.assertTrue(Alert.objects.filter(wa_state="skipped").exists())
            self.rate(self.local, 2)
            gateway.return_value.request.side_effect = TimeoutError()
            call_command("process_whatsapp")
            call_command("process_whatsapp")
            gateway.return_value.request.assert_called_once()
            self.assertTrue(Alert.objects.filter(wa_state="uncertain").exists())

    def subscribe(self):
        return self.client.post("/mobile/", {
            "endpoint": "https://fcm.googleapis.com/fcm/send/example",
            "keys": {"auth": "a"*22, "p256dh": "b"*87}
        }, content_type="application/json")

    @override_settings(PUSH_PRIVATE="test", PUSH_PUBLIC="test", PUSH_CONTACT="mailto:a@example.org")
    def test_mobile_scope_logout(self):
        from django.core.management import call_command
        from unittest.mock import patch
        from .models import PushDevice
        self.assertTrue(self.subscribe().json()["active"])
        self.rate(self.local, 2)
        with patch("feedback.management.commands.process_push.webpush") as send:
            call_command("process_push")
            send.assert_not_called()
            self.rate(self.loc, 2)
            self.assertEqual(self.client.get("/mobile/").json()["unread"], 1)
            call_command("process_push")
            call_command("process_push")
            send.assert_called_once()
            self.assertNotIn("Lobby", send.call_args.kwargs["data"])
        self.client.logout()
        self.assertFalse(PushDevice.objects.exists())

    @override_settings(PUSH_PRIVATE="test", PUSH_PUBLIC="test", PUSH_CONTACT="mailto:a@example.org")
    def test_mobile_read_disable(self):
        from django.core.management import call_command
        from unittest.mock import patch
        self.assertEqual(self.client.post("/mobile/", {"endpoint":"https://example.org/"},
                                          content_type="application/json").status_code, 400)
        self.subscribe()
        self.rate(self.loc, 2)
        Alert.objects.update(read_at=timezone.now())
        with patch("feedback.management.commands.process_push.webpush") as send:
            call_command("process_push")
            send.assert_not_called()
        self.assertFalse(self.client.post("/mobile/", {"disable": True},
                                          content_type="application/json").json()["active"])
        self.assertContains(self.client.get("/alerts/"), "pushToggle")

    def test_mobile_off(self):
        self.assertEqual(self.subscribe().status_code, 400)
        self.assertEqual(self.client.get("/mobile/").json()["key"], "")

    def test_calendar_reports(self):
        from datetime import date
        from feedback.reports import window, midnight, summary
        today = date(2024, 3, 4)
        self.assertEqual(window(today, "weekly"), (date(2024, 2, 26), today))
        self.assertEqual(window(today, "monthly"), (date(2024, 2, 1), date(2024, 3, 1)))
        self.rate(self.loc, 1)
        self.rate(self.local, 1)
        Rating.objects.update(created_at=midnight(today)-timedelta(minutes=1))
        body = summary(self.b, "daily", today)
        self.assertIn("Ratings received · 1", body)
        self.assertIn("23:00–23:59 (1)", body)
        self.assertNotIn("East Lobby", body)
        self.assertContains(self.client.get("/reports/"), "Weekly report")
        self.assertEqual(self.client.post("/reports/", {"hospital": self.a.pk}).status_code, 403)

    @override_settings(ALERT_EMAIL=True, EMAIL_HOST="test", DEFAULT_FROM_EMAIL="it@example.org")
    def test_management_reports(self):
        from django.core import mail
        from django.core.management import call_command
        self.it.email = "manager@example.org"
        self.it.save()
        self.client.post("/reports/", {"hospital": self.b.pk, "frequency": ["daily", "monthly"]})
        call_command("management_reports")
        self.assertFalse(mail.outbox)
        for _ in range(2):
            call_command("management_reports", send=True)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("West", mail.outbox[0].body)
        self.client.post("/reports/", {"hospital": self.b.pk, "frequency": ["weekly"]})
        self.it.email = "changed@example.org"
        self.it.save()
        call_command("management_reports", send=True)
        self.assertEqual(len(mail.outbox), 2)

    def test_prevention_plan(self):
        from .models import CleaningRound
        from .reports import midnight
        from datetime import time
        today = timezone.localdate()
        for days, score in [(6,1),(6,1),(13,1),(20,3),(27,3),(34,1)]:
            self.rate(self.loc, score)
            Rating.objects.filter(pk=Rating.objects.latest("pk").pk).update(
                created_at=midnight(today-timedelta(days=days))+timedelta(hours=11))
        result = self.client.get("/prevention/")
        self.assertNotContains(result, "East Lobby")
        self.assertContains(result, "50% recurrence")
        row, = result.context["rows"]
        draft = self.client.get("/rounds/", dict(day=row["day"], hour=row["hour"],
                                                  site=self.loc.public_id, early=1))
        self.assertEqual(draft.context["form"].initial["clock"], time(9,30))
        self.assertFalse(CleaningRound.objects.exists())
        visit = CleaningRound.objects.create(location=self.loc, starts=row["start"],
                                             due=row["start"]+timedelta(minutes=30))
        self.assertContains(self.client.get("/prevention/"), "Existing round overlaps")
        visit.cancelled = timezone.now()
        visit.save()
        self.assertContains(self.client.get("/prevention/"), "Draft round")

    def test_prevention_sparse(self):
        self.rate(self.loc, 1)
        self.assertContains(self.client.get("/prevention/"), "No recurring time windows")
        self.create("clean1", "Staff")
        self.assertEqual(self.client.get("/prevention/").status_code, 403)

    def test_scorecard_periods(self):
        from .models import CleaningRound
        person = User.objects.create_user("staff39")
        person.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
        Membership.objects.create(user=person, hospital=self.b)
        now = timezone.now()
        self.rate(self.loc, 1)
        Request.objects.update(assigned_to=person, status="done", created_at=now-timedelta(minutes=20),
                               started_at=now-timedelta(minutes=15), resolved_at=now)
        for site, age in [(self.loc, 2), (self.loc, 10), (self.local, 3)]:
            end = now-timedelta(days=age)
            CleaningRound.objects.create(location=site, cleaner=person, completed=end,
                starts=end-timedelta(hours=1), due=end-timedelta(minutes=1))
        response = self.client.get("/scorecards/")
        self.assertContains(response, "50% on time")
        self.assertEqual(response.context["cards"][0]["median"], 5)
        self.assertEqual(self.client.get("/scorecards/?days=30").context["total"], 3)
        self.client.force_login(person)
        self.assertEqual(self.client.get("/scorecards/").status_code, 403)

    def test_scorecard_suggestions(self):
        from .models import Shift
        person = User.objects.create_user("free39")
        person.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
        Membership.objects.create(user=person, hospital=self.b)
        for _ in range(2):
            self.rate(self.loc, 1)
        now = timezone.now()
        Shift.objects.create(worker=person, location=self.loc, start=now-timedelta(hours=1),
                             end=now+timedelta(hours=1))
        response = self.client.get("/scorecards/")
        suggestion, = response.context["suggestions"]
        self.assertEqual(suggestion["worker"], person)
        self.assertTrue(suggestion["local"])
        self.assertFalse(Request.objects.filter(assigned_to=person).exists())
        Request.objects.update(status="active")
        self.assertFalse(self.client.get("/scorecards/").context["suggestions"])

    def test_executive_heatmap(self):
        from .reports import midnight
        end = midnight(timezone.localdate())
        for site, score, hours in [(self.loc,1,14),(self.loc,3,13),(self.local,1,14),
                                   (self.local,1,20),(self.local,1,19),(self.loc,1,190)]:
            self.rate(site, score)
            Rating.objects.filter(pk=Rating.objects.latest("pk").pk).update(
                created_at=end-timedelta(hours=hours))
        page = self.client.get("/group/", {"slot": f"{self.b.pk}-10"})
        self.assertContains(page, "Executive command centre")
        focus = page.context["focus"]
        self.assertEqual((focus["volume"], focus["poor"]), (2, 1))
        self.assertEqual([r["location__name"] for r in focus["locations"]], ["West Lobby"])
        west = next(r for r in page.context["rows"] if r["pk"] == self.b.pk)
        self.assertEqual(west["gap"], -30)
        self.assertEqual(sum(c["poor"] for c in west["cells"]), west["poor"])
        self.assertIsNone(self.client.get("/group/?slot=invalid").context["focus"])
        self.create("manager40", "Manager")
        self.assertEqual(self.client.get("/group/").status_code, 403)
        self.assertNotContains(self.client.get("/compare/"), "Executive command centre")

    def test_executive_empty(self):
        result = self.client.get("/group/")
        self.assertIsNone(result.context["focus"])
        self.assertEqual(result.context["peak"], 0)

    def test_appearance(self):
        self.assertContains(self.client.get("/branding/"), "show_hotspots")
        path = f"/rate/{self.loc.public_id}/"
        settings = dict(hospital=self.b.pk, brand_name="West & Care", brand_mark="♥",
                        brand_color="#1857a4", show_trend="on")
        self.assertRedirects(self.client.post("/branding/", settings), "/branding/")
        for url in (path, path+"thanks/", "/"):
            self.assertContains(self.client.get(url), "West &amp; Care")
        dashboard = self.client.get("/")
        self.assertContains(dashboard, "Feedback trend")
        self.assertNotContains(dashboard, "Cleanliness sentiment")
        self.assertNotContains(dashboard, "Areas needing attention")
        self.assertNotContains(self.client.get(f"/rate/{self.local.public_id}/"), "West &amp; Care")
        self.client.post("/branding/", dict(settings, brand_color="red"))
        self.b.refresh_from_db()
        self.assertEqual(self.b.brand_color, "#1857a4")
        self.assertEqual(self.client.post("/branding/", dict(settings, hospital=self.a.pk)).status_code, 403)
        self.client.post("/branding/", {"hospital": self.b.pk, "action": "reset"})
        self.assertContains(self.client.get("/"), "Cleanliness sentiment")
        self.assertNotContains(self.client.get(path), "West &amp; Care")

    def test_brand_access(self):
        self.create("mgr41", "Manager")
        self.assertEqual(self.client.get("/branding/").status_code, 403)
        self.assertEqual(self.client.post("/branding/", {"hospital":self.b.pk}).status_code, 403)

    def test_qr_access(self):
        from .models import FormTraffic
        path = f"/rate/{self.loc.public_id}/"
        access = f"/locations/{self.loc.public_id}/access/"
        token = self.client.get(path+"?src=qr").context["token"]
        self.client.get(path+"?lang=ml")
        self.client.get(path)
        row = FormTraffic.objects.get()
        self.assertEqual((row.qr, row.direct), (1,1))
        self.assertEqual(self.client.get(access).status_code, 405)
        self.assertEqual(self.client.post(f"/locations/{self.local.public_id}/access/",
                                          {"action":"pause"}).status_code, 404)
        self.client.post(access, {"action":"pause"})
        self.assertContains(self.client.get("/locations/"), "Resume feedback")
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post(path, {"token":token,"score":1}).status_code, 403)
        self.assertFalse(Rating.objects.exists())
        self.loc.refresh_from_db()
        self.assertTrue(self.loc.active)
        self.client.post(access, {"action":"resume"})
        self.rate(self.loc, 1)
        self.assertEqual(Request.objects.count(), 1)
        self.assertContains(self.client.get("/locations/?days=30"), "1 submission")
        self.create("worker42","Staff")
        self.assertEqual(self.client.post(access,{"action":"pause"}).status_code,403)

    def test_qr_brand_and_period(self):
        from .models import FormTraffic
        self.b.brand_name = "West Care"
        self.b.save()
        self.assertContains(self.client.get(f"/locations/{self.loc.public_id}/poster/"), "West Care")
        FormTraffic.objects.create(location=self.loc, day=timezone.localdate()-timedelta(days=8), qr=72)
        self.assertNotContains(self.client.get("/locations/"), ">72</b>")
        self.assertContains(self.client.get("/locations/?days=30"), ">72</b>")

    def test_qr_batch_and_csv(self):
        import csv
        import io
        paused = Location.objects.create(hospital=self.b, name="=West Annex",feedback_enabled=False)
        Location.objects.create(hospital=self.b, name="Old wing",active=False)
        self.rate(self.loc,3)
        page = self.client.get("/locations/?format=posters")
        self.assertContains(page, "West Lobby")
        self.assertNotContains(page, "East Lobby")
        self.assertNotContains(page, "West Annex")
        self.assertNotContains(page, "Old wing")
        response = self.client.get("/locations/?days=30&format=csv")
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows),3)
        by_name = {r["Location"]:r for r in rows}
        self.assertEqual(by_name["'=West Annex"]["Status"],"Paused")
        self.assertEqual(by_name["West Lobby"]["Submissions"],"1")
        self.assertEqual(by_name["West Lobby"]["QR opens"],"0")
        self.assertEqual(by_name["Old wing"]["Status"],"Inactive")
        self.create("staff43","Staff")
        for fmt in ("posters","csv"):
            self.assertEqual(self.client.get("/locations/?format="+fmt).status_code,403)

    def test_inventory_lifecycle(self):
        from .models import Supply
        path = "/inventory/"
        create = dict(action="create", hospital=self.b.pk, name="Towels", unit="rolls", balance=8, threshold=3)
        self.assertRedirects(self.client.post(path, create), path)
        item = Supply.objects.get()
        self.create("worker45","Staff")
        self.assertEqual(self.client.post(path, create).status_code,403)
        body = dict(hospital=self.b.pk,item=item.pk,action="use",quantity=5,revision=0,location=self.loc.pk)
        self.assertRedirects(self.client.post(path,body),path)
        self.assertEqual(self.client.post(path,body).status_code,409)
        self.assertContains(self.client.get("/"),"1 stock alert")
        self.assertContains(self.client.get(path),"5 used in 7 days")
        self.assertEqual(self.client.post(path,dict(body,revision=1)).status_code,400)
        self.client.post(path,dict(body,revision=1,action="request"))
        receipt = dict(body,revision=2,action="receive")
        self.assertEqual(self.client.post(path,receipt).status_code,403)
        self.client.force_login(self.it)
        self.client.post("/switch/", {"hospital":self.b.pk})
        self.assertRedirects(self.client.post(path,receipt),path)
        self.assertEqual(self.client.post(path,receipt).status_code,409)
        item.refresh_from_db()
        self.assertEqual((item.balance,item.pending,item.entries.count()),(8,0,4))

    def test_inventory_scope(self):
        from .models import Supply
        other = Supply.objects.create(hospital=self.a,name="East towels",unit="rolls",balance=10)
        item = Supply.objects.create(hospital=self.b,name="West towels",unit="rolls",balance=10)
        self.assertNotContains(self.client.get("/inventory/"),"East towels")
        base = dict(hospital=self.b.pk, item=item.pk,revision=0,action="use",quantity=1)
        for changes, code in [({"location":self.local.pk},404),({"item":other.pk},404),
                              ({"quantity":-1},400),({"hospital":self.a.pk},403)]:
            self.assertEqual(self.client.post("/inventory/",dict(base,**changes)).status_code,code)
        self.assertFalse(item.entries.exists())

    def test_corrective_audit(self):
        from .models import CleaningAudit
        from .audits import snapshot
        path = "/audits/"
        worker = User.objects.create_user("clean46")
        worker.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
        Membership.objects.create(user=worker,hospital=self.b)
        post = dict(action="record",sheet=snapshot(self.loc),department="OPD",q0="fail",
                    q1="pass",q2="pass",worker=worker.pk,instruction="Dry floor")
        self.assertEqual(self.client.post(path,dict(post,instruction="")).status_code,400)
        self.assertEqual(self.client.post(path,dict(post,sheet=snapshot(self.local))).status_code,404)
        self.assertRedirects(self.client.post(path,post),path)
        audit = CleaningAudit.objects.get()
        self.assertContains(self.client.get(path),"67%")
        self.client.force_login(worker)
        self.assertContains(self.client.get(path),"Dry floor")
        self.assertEqual(self.client.post(path,post).status_code,403)
        self.assertEqual(self.client.get(path+"?format=csv").status_code,403)
        step = dict(audit=audit.pk,revision=0,action="submit",note="Dry now")
        self.assertRedirects(self.client.post(path,step),path)
        self.assertEqual(self.client.post(path,step).status_code,409)
        self.assertEqual(self.client.post(path,dict(step,action="verify")).status_code,403)
        self.client.force_login(self.it)
        self.client.post("/switch/",{"hospital":self.b.pk})
        self.assertEqual(self.client.post(path,dict(step,revision=1,action="return",note="")).status_code,400)
        self.client.post(path,dict(step,revision=1,action="verify",note="Checked"))
        audit.refresh_from_db()
        self.assertEqual((audit.state,audit.passed,len(audit.history)),("verified",2,2))
        self.assertContains(self.client.get(path+"?format=csv"),"Dry now")

    def test_audit_change(self):
        from .audits import snapshot
        sheet=snapshot(self.loc)
        self.loc.checklist=["New task"]
        self.loc.save()
        self.assertEqual(self.client.post("/audits/",{"action":"record","sheet":sheet}).status_code,409)
        self.assertEqual(self.client.get("/audits/?site="+str(self.local.public_id)).status_code,404)

    def test_audit_deadline_and_transfer(self):
        from .models import CleaningAudit
        from .audits import snapshot
        def cleaner(name, site):
            worker = User.objects.create_user(name)
            worker.groups.add(Group.objects.get_or_create(name="Housekeeping Staff")[0])
            Membership.objects.create(user=worker,hospital=site)
            return worker
        first = cleaner("first47",self.b)
        second = cleaner("second47",self.b)
        other = cleaner("other47",self.a)
        path = "/audits/"
        post = dict(action="record",sheet=snapshot(self.loc),department="OPD",q0="fail",
                    q1="pass",q2="pass",worker=first.pk,instruction="Dry floor",hours=2)
        self.assertEqual(self.client.post(path,dict(post,hours=0)).status_code,400)
        self.client.post(path,post)
        audit = CleaningAudit.objects.get()
        self.assertAlmostEqual((audit.due_at-timezone.now()).total_seconds(),7200,delta=10)
        audit.due_at = timezone.now()-timedelta(minutes=2)
        audit.save()
        move = dict(action="reassign",worker=second.pk,note="Shift change",revision=0,audit=audit.pk)
        self.assertEqual(self.client.post(path,dict(move,worker=other.pk)).status_code,404)
        self.assertEqual(self.client.post(path,dict(move,note=" ")).status_code,400)
        self.assertRedirects(self.client.post(path,move),path)
        self.assertEqual(self.client.post(path,dict(move,worker=first.pk)).status_code,409)
        self.client.force_login(first)
        self.assertNotContains(self.client.get(path),"Dry floor")
        self.client.force_login(second)
        self.assertContains(self.client.get("/"),"1 overdue audit action")
        self.assertContains(self.client.get(path+"?late=1"),"Shift change")
        self.client.post(path,dict(move,revision=1,action="submit"))
        self.client.force_login(self.it)
        self.client.post("/switch/",{"hospital":self.b.pk})
        self.assertContains(self.client.get(path+"?late=1"),"Dry floor")
        self.client.post(path,dict(move,revision=2,action="verify"))
        latest = CleaningAudit.objects.get()
        self.assertEqual(latest.due_at,audit.due_at)
        self.assertEqual(latest.timing,"Verified late")
        self.assertContains(self.client.get(path+"?format=csv"),"Verified late")
        self.assertNotContains(self.client.get("/"),"overdue audit action")

    def test_audit_plan_cycle(self):
        from .models import AuditPlan, CleaningAudit
        from .audits import snapshot
        path = "/audits/"
        day = timezone.localdate()
        create = dict(action="schedule", location=self.loc.pk, department="OPD", first=day, frequency="weekly")
        self.assertRedirects(self.client.post(path,create),path)
        plan = AuditPlan.objects.get()
        self.assertContains(self.client.get("/"),"1 scheduled audit due")
        self.assertContains(self.client.get(path,{"plan":plan.pk}),"Scheduled audit")
        record = dict(action="record",sheet=snapshot(self.loc),department="OPD",q0="pass",q1="pass",
                      q2="pass",plan=plan.pk,scheduled_for=day)
        self.client.post(path,dict(action="pause",plan=plan.pk))
        self.assertEqual(self.client.post(path,record).status_code,409)
        self.client.post(path,dict(action="resume",plan=plan.pk))
        self.assertRedirects(self.client.post(path,record),path)
        self.assertEqual(self.client.post(path,record).status_code,409)
        self.assertEqual(CleaningAudit.objects.get().scheduled_for,day)
        self.assertEqual(AuditPlan.objects.get().due,day+timedelta(days=7))
        self.assertContains(self.client.get(path),"Hospital benchmarks")
        self.create("leader48","Manager")
        self.assertNotContains(self.client.get(path),"Hospital benchmarks")
        self.assertEqual(self.client.post(path,dict(create,location=self.local.pk)).status_code,400)
        self.create("staff48","Staff")
        self.assertEqual(self.client.post(path,create).status_code,403)

    def test_monthly_anchor(self):
        from datetime import date
        from .models import AuditPlan
        from .audit_plans import following
        plan=AuditPlan(frequency="monthly",first=date(2024,1,31),due=date(2024,1,31))
        self.assertEqual(following(plan,plan.first),date(2024,2,29))
        self.assertEqual(following(plan,date(2024,2,29)),date(2024,3,31))
        self.assertEqual(following(plan,date(2024,12,31)),date(2025,1,31))

    def test_audit_weighted_trend(self):
        from .models import CleaningAudit
        from .audit_plans import benchmarks
        for loc,passed,total,days in [(self.loc,1,1,2),(self.loc,1,3,3),(self.loc,0,2,42),
                                      (self.local,2,2,4)]:
            obj=CleaningAudit.objects.create(location=loc, department="Test", auditor=self.it,
                results=[], passed=passed,total=total)
            CleaningAudit.objects.filter(pk=obj.pk).update(created=timezone.now()-timedelta(days=days))
        summary,=benchmarks(self.b,False)
        self.assertEqual((summary["current"],summary["previous"],summary["delta"]),(50,0,50))
        self.assertContains(self.client.get("/audits/"),"+50.0 pp")
