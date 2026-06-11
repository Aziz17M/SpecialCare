from rest_framework import serializers

from apps.alerts.models import Alert
from apps.children.models import Child, NeedType
from apps.children.services import compute_priority_score
from apps.sessions.models import TherapySession


class NeedTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = NeedType
        fields = ['id', 'name', 'severity_weight']


class ChildSerializer(serializers.ModelSerializer):
    needs = NeedTypeSerializer(many=True, read_only=True)
    need_ids = serializers.PrimaryKeyRelatedField(
        many=True, queryset=NeedType.objects.all(),
        write_only=True, source='needs',
    )
    assigned_practitioners_emails = serializers.SerializerMethodField()
    priority_score_breakdown = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    governorate_display = serializers.CharField(source='get_governorate_display', read_only=True)

    class Meta:
        model = Child
        fields = [
            'id', 'first_name', 'last_name', 'date_of_birth', 'gender',
            'governorate', 'governorate_display', 'status', 'status_display',
            'priority_score', 'priority_score_breakdown',
            'needs', 'need_ids',
            'assigned_practitioners_emails',
            'notes', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'priority_score', 'created_at', 'updated_at']

    def get_assigned_practitioners_emails(self, obj):
        return list(obj.assigned_practitioners.values_list('email', flat=True))

    def get_priority_score_breakdown(self, obj):
        _, breakdown = compute_priority_score(obj)
        return breakdown

    def validate_needs(self, value):
        if not value:
            raise serializers.ValidationError('Au moins un type de besoin est requis.')
        return value


class TherapySessionSerializer(serializers.ModelSerializer):
    child_name = serializers.CharField(source='child.__str__', read_only=True)
    practitioner_email = serializers.EmailField(source='practitioner.email', read_only=True)
    session_type_name = serializers.CharField(source='session_type.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = TherapySession
        fields = [
            'id', 'child', 'child_name', 'practitioner', 'practitioner_email',
            'session_date', 'session_type', 'session_type_name',
            'status', 'status_display', 'notes', 'recommendations',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate(self, data):
        child = data.get('child') or (self.instance.child if self.instance else None)
        if child and child.status == 'CLOSED':
            raise serializers.ValidationError(
                'Impossible de créer une séance pour un dossier clôturé.'
            )
        session_date = data.get('session_date')
        if session_date:
            from django.utils import timezone
            today = timezone.now().date()
            if (session_date - today).days > 30:
                raise serializers.ValidationError(
                    {'session_date': 'La date ne peut pas dépasser 30 jours dans le futur.'}
                )
        return data


class AlertSerializer(serializers.ModelSerializer):
    child_name = serializers.CharField(source='child.__str__', read_only=True)
    alert_type_display = serializers.CharField(source='get_alert_type_display', read_only=True)
    severity_display = serializers.CharField(source='get_severity_display', read_only=True)

    class Meta:
        model = Alert
        fields = [
            'id', 'child', 'child_name', 'alert_type', 'alert_type_display',
            'severity', 'severity_display', 'message', 'triggered_by',
            'is_read', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']
