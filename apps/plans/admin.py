from django.contrib import admin
from .models import InterventionPlan


@admin.register(InterventionPlan)
class InterventionPlanAdmin(admin.ModelAdmin):
    list_display = ('child', 'status', 'created_by', 'validated_by', 'start_date', 'end_date', 'created_at')
    list_filter = ('status',)
    search_fields = ('child__first_name', 'child__last_name', 'created_by__username')
    readonly_fields = ('id', 'created_at', 'updated_at', 'validated_at')
    date_hierarchy = 'created_at'
