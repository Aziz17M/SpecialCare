from django.contrib import admin
from .models import TherapySession


@admin.register(TherapySession)
class TherapySessionAdmin(admin.ModelAdmin):
    list_display = ('child', 'practitioner', 'session_date', 'session_type', 'status', 'created_at')
    list_filter = ('status', 'session_type', 'session_date')
    search_fields = ('child__first_name', 'child__last_name', 'practitioner__username')
    readonly_fields = ('id', 'created_at', 'updated_at')
    date_hierarchy = 'session_date'
