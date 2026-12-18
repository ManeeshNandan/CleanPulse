from django.contrib import admin
from .models import Location, Rating, Request, Event


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("name", "building", "floor", "active")
    list_filter = ("active", "building")
    search_fields = ("name", "building", "floor")
    readonly_fields = ("public_id",)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Rating)
class RatingAdmin(ReadOnlyAdmin):
    list_display = ("location", "score", "created_at")
    list_filter = ("score", "location")


@admin.register(Request)
class RequestAdmin(ReadOnlyAdmin):
    list_display = ("reference", "queue", "status", "assigned_to", "created_at")


@admin.register(Event)
class EventAdmin(ReadOnlyAdmin):
    list_display = ("request", "actor", "action", "created_at")
