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

    def test_device_pairing(self):
        from django.test import Client
        from .models import DisplayDevice
        tv = Client()
        for name in ("First","Second"):
            loc = Location.objects.create(name=name,hospital=self.site)
            rating = Rating.objects.create(location=loc, score=1, submission_id=uuid4())
            Request.objects.create(rating=rating,queue="staff")
            CleaningRound.objects.create(location=loc, starts=timezone.now(),
                                         due=timezone.now()+timedelta(hours=1))
        body = dict(action="create",unit=self.site.pk,name="Test TV",location=loc.pk)
        response = self.client.post("/devices/",body)
        code = response.context["code"]
        device = DisplayDevice.objects.get()
        self.assertNotEqual(code,device.code_hash)
        self.assertEqual(tv.get("/tv/data/").status_code,403)
        self.assertRedirects(tv.post("/tv/",{"code":code}),"/tv/")
        self.assertContains(tv.get("/tv/"),"/tv/data/")
        self.assertContains(Client().post("/tv/",{"code":code}),"already used")
        self.assertEqual(tv.get("/devices/").status_code,302)
        data = tv.get("/tv/data/").json()
        self.assertEqual([r["place"] for r in data["jobs"]],["Second"])
        self.assertEqual([r["place"] for r in data["rounds"]],["Second"])
        foreign = Location.objects.create(name="Other",hospital=Hospital.objects.create(name="Other"))
        change = dict(body,device=device.pk,action="scope")
        self.assertEqual(self.client.post("/devices/",dict(change,location=foreign.pk)).status_code,404)
        self.client.post("/devices/",dict(change,location="all"))
        self.assertEqual(len(tv.get("/tv/data/").json()["jobs"]),2)
        self.client.post("/devices/",dict(change,action="revoke"))
        self.assertEqual(tv.get("/tv/data/").status_code,403)

    def test_screen_health(self):
        from .models import DisplayDevice
        body = dict(action="create",unit=self.site.pk,name="Test TV",location="all")
        self.client.post("/devices/",body)
        url = "/devices/?health=1"
        rows = self.client.get(url).json()
        self.assertTrue(rows[0]["waiting"])
        self.assertEqual(set(rows[0]), {"id","age","remaining","waiting","inactive"})
        DisplayDevice.objects.update(code_hash=None,last_seen=timezone.now()-timedelta(seconds=70))
        self.assertGreater(self.client.get(url).json()[0]["age"],60000)
        DisplayDevice.objects.update(revoked=True)
        self.assertEqual(self.client.get(url).json(),[])
        self.person.groups.set([Group.objects.get_or_create(name="Housekeeping Staff")[0]])
        self.assertEqual(self.client.get(url).status_code,403)

    def test_expiry(self):
        from django.test import Client
        from .models import DisplayDevice
        body = dict(action="create",unit=self.site.pk,name="Test TV",location="all")
        code = self.client.post("/devices/",body).context["code"]
        DisplayDevice.objects.update(expires=timezone.now()-timedelta(seconds=1))
        self.assertContains(Client().post("/tv/",{"code":code}),"invalid")
        self.person.groups.set([Group.objects.get_or_create(name="Housekeeping Staff")[0]])
        self.assertEqual(self.client.post("/devices/",body).status_code,403)
