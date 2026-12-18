from feedback.group import Portal
from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path, include

urlpatterns = [
    path("login/staff/", Portal.as_view(), name="staff_login"),
    path("login/manager/", Portal.as_view(), name="manager_login"),
    path("admin/", admin.site.urls),
    path("login/", Portal.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("", include("feedback.urls")),
]
