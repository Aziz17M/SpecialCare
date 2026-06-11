from django.contrib import admin
from .models import Child, NeedType


@admin.register(NeedType)
class NeedTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'severity_weight', 'description')
    list_filter = ('severity_weight',)
    search_fields = ('name',)


@admin.register(Child)
class ChildAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'date_of_birth', 'gender', 'governorate', 'status', 'priority_score', 'created_at')
    list_filter = ('status', 'gender', 'governorate', 'needs')
    search_fields = ('first_name', 'last_name')
    filter_horizontal = ('needs', 'assigned_practitioners')
    readonly_fields = ('id', 'priority_score', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'
