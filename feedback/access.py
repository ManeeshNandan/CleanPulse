from django.core.exceptions import PermissionDenied
from django.db.models import Q
from .models import Hospital, Membership

groups = {
    "Head": "Housekeeping Heads",
    "Manager": "Housekeeping Managers",
    "Staff": "Housekeeping Staff",
}
allowed = {
    "IT Manager": ["Head", "Manager", "Staff"],
    "Head": ["Manager"],
    "Manager": ["Staff"],
    "Staff": [],
}


def rank(user):
    if user.is_superuser:
        return "IT Manager"
    names = set(user.groups.values_list("name", flat=True))
    for title, group in groups.items():
        if group in names:
            return title
    raise PermissionDenied


def unit(request):
    if not hasattr(request, "_unit"):
        id = (
            request.session.get("hospital", 1)
            if request.user.is_superuser
            else getattr(getattr(request.user, "membership", None), "hospital_id", 1)
        )
        request._unit = Hospital.objects.get(pk=id)
    return request._unit


def local_users(qs, hospital):
    match = Q(membership__hospital=hospital)
    if hospital.pk == 1:
        match |= Q(membership__isnull=True)
    return qs.filter(match)


def context(request):
    if not request.user.is_authenticated or request.path.startswith(
        ("/admin/", "/rate/", "/login/")
    ):
        return {}
    try:
        title = rank(request.user)
    except PermissionDenied:
        return {}
    return dict(
        title_role=title,
        facility=unit(request),
        facilities=Hospital.objects.all() if request.user.is_superuser else [],
    )
