from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, AuditLog


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'practitioner_type', 'is_active')
    list_filter = ('role', 'practitioner_type', 'is_active', 'is_staff')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    fieldsets = UserAdmin.fieldsets + (
        ('Rôle & Type', {'fields': ('role', 'practitioner_type')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Rôle & Type', {'fields': ('role', 'practitioner_type')}),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'target_model', 'target_id', 'result', 'ip_address')
    list_filter = ('action', 'result', 'target_model')
    search_fields = ('user__username', 'action', 'target_id', 'reason')
    readonly_fields = ('id', 'timestamp')
    ordering = ('-timestamp',)
