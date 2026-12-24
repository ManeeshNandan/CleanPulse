from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Hospital, Location, Rating, Request, CleaningRound, Membership


@override_settings(SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False)
class DisplayTests(TestCase):
    def setUp(self):
        self.person = User.objects.create_user("display-manager")
        self.person.groups.add(Group.objects.get_or_create(name="Housekeeping Managers")[0])
        self.site = Hospital.objects.create(name="Screen A")
        Membership.objects.create(user=self.person, hospital=self.site)
        self.client.force_login(self.person)
        self.params = dict(user=self.person.pk, unit=self.site.pk)

    def test_scope(self):
        now = timezone.now()
        for hospital in (self.site, Hospital.objects.create(name="Screen B")):
            loc = Location.objects.create(name=hospital.name+" Lobby", hospital=hospital)
            rating = Rating.objects.create(location=loc, score=1, comment="Visitor note", submission_id=uuid4())
            Request.objects.create(rating=rating, queue="staff")
            for hours in [1, 3]:
                CleaningRound.objects.create(location=loc, starts=now+timedelta(hours=hours),
                    due=now+timedelta(hours=hours+1), instructions="Private instructions")
        self.assertContains(self.client.get("/display/"), "/display/data/")
        response = self.client.get("/display/data/",self.params)
        self.assertEqual(len(response.json()["jobs"]),1)
        self.assertEqual(len(response.json()["rounds"]),1)
        self.assertIn("no-store",response["Cache-Control"])
        for text in ["Screen B","Visitor note","Private instructions","display-manager"]:
            self.assertNotContains(response,text)
        Request.objects.update(status="done")
        CleaningRound.objects.update(cancelled=now)
        result = self.client.get("/display/data/",self.params).json()
        self.assertEqual(result["jobs"]+result["rounds"],[])

    def test_access(self):
        for field in ("user","unit"):
            self.assertEqual(self.client.get("/display/data/",dict(self.params,**{field:0})).status_code,403)
        self.person.groups.set([Group.objects.get_or_create(name="Housekeeping Staff")[0]])
        for path in ("/display/","/display/data/"):
            self.assertEqual(self.client.get(path,self.params).status_code,403)
        self.client.logout()
        self.assertEqual(self.client.get("/display/data/",self.params).status_code,302)
