from django.contrib import admin
from .models import Alert


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ('child', 'alert_type', 'severity', 'is_read', 'triggered_by', 'created_at')
    list_filter = ('alert_type', 'severity', 'is_read')
    search_fields = ('child__first_name', 'child__last_name', 'message')
    readonly_fields = ('id', 'created_at')
    date_hierarchy = 'created_at'
    actions = ['mark_as_read']

    @admin.action(description='Marquer comme lues')
    def mark_as_read(self, request, queryset):
        queryset.update(is_read=True)
