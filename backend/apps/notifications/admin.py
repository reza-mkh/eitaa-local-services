from django.contrib import admin

from apps.notifications.models import (
    Notification,
    NotificationDelivery,
    UserNotificationPreference,
)


class ReadOnlyAdminMixin:
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(
            field.name
            for field in self.model._meta.concrete_fields
        )


@admin.register(Notification)
class NotificationAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "title",
        "user",
        "event_type",
        "is_read",
        "is_deleted",
        "is_archived",
        "created_at",
    )
    list_filter = (
        "event_type",
        "is_read",
        "is_deleted",
        "is_archived",
    )
    search_fields = (
        "title",
        "message",
        "user__first_name",
        "user__last_name",
        "user__eitaa_user_id",
    )


@admin.register(UserNotificationPreference)
class UserNotificationPreferenceAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "user",
        "normal_notifications_enabled",
        "updated_at",
    )
    search_fields = (
        "user__first_name",
        "user__last_name",
        "user__eitaa_user_id",
    )


@admin.register(NotificationDelivery)
class NotificationDeliveryAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "notification",
        "channel",
        "status",
        "attempt_count",
        "last_attempt_at",
        "sent_at",
    )
    list_filter = (
        "channel",
        "status",
    )