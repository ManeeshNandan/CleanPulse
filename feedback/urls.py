from . import devices
from .display import display
from .audits import audits
from .inventory import inventory
from .branding import branding
from .scorecards import overview
from .prevention import prevention
from .reports import reports
from .mobile import mobile
from django.views.generic import TemplateView
from .handover import handover
from .reminders import reminders
from .outcomes import outcomes
from . import rounds
from .issues import issues
from .comparison import comparison
from .insights import insights
from . import group
from django.urls import path
from . import views

from .digests import digest_log

from .escalations import escalation_report

urlpatterns = [
    path("devices/", devices.devices, name="devices"),
    path("tv/", devices.tv, name="tv"),
    path("tv/data/", devices.tv_data, name="tv_data"),
    path("display/", display, name="display"),
    path("display/data/", display, {"feed": True}, name="display_data"),
    path("audits/", audits, name="audits"),
    path("inventory/", inventory, name="inventory"),
    path("locations/<uuid:public_id>/access/", views.feedback_access, name="feedback_access"),
    path("branding/", branding, name="branding"),
    path("scorecards/", overview, name="scorecards"),
    path("prevention/", prevention, name="prevention"),
    path("reports/", reports, name="reports"),
    path("mobile/", mobile),
    path("cleanpulse-worker.js", TemplateView.as_view(template_name="feedback/worker.js", content_type="text/javascript")),
    path("escalations/", escalation_report, name="escalations"),
    path("round-transfer-count/", rounds.transfer_count, name="transfer_count"),
    path("handover/", handover, name="handover"),
    path("digests/", digest_log, name="digest_log"),
    path("inspection-reminders/", reminders, name="inspection_reminders"),
    path("outcomes/", outcomes, name="outcomes"),
    path("rounds/", rounds.rounds, name="rounds"),
    path("rounds/<int:pk>/", rounds.update, name="round_update"),
    path("issues/", issues, name="issues"),
    path("group/", comparison, {"group": True}, name="group_overview"),
    path("compare/", comparison, name="compare"),
    path("insights/", insights, name="insights"),
    path("team/", group.team, name="team"),
    path("switch/", group.switch, name="switch"),
    path("ratings/", group.scale, name="scale"),
    path("performance/", views.performance, name="performance"),
    path("quality/", views.quality, name="quality"),
    path("quality/<uuid:public_id>/", views.inspect_work, name="inspect_work"),
    path("alerts/", views.alerts, name="alerts"),
    path("requests/<uuid:public_id>/photo/<str:stage>/", views.photo, name="photo"),
    path("locations/<uuid:public_id>/configure/", views.configure, name="configure"),
    path("", views.dashboard, name="dashboard"),
    path("rate/<uuid:public_id>/", views.rate, name="rate"),
    path("rate/<uuid:public_id>/thanks/", views.thanks, name="thanks"),
    path("requests/<uuid:public_id>/action/", views.action, name="action"),
    path("locations/", views.locations, name="locations"),
    path("locations/<uuid:public_id>/poster/", views.poster, name="poster"),
    path("locations/<uuid:public_id>/qr.png", views.qr_image, name="qr_image"),
    path("reports.csv", views.export, name="export"),
]
