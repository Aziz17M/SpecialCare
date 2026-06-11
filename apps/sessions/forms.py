from django import forms
from django.utils import timezone
from apps.children.models import Child
from .models import TherapySession


class TherapySessionForm(forms.ModelForm):
    class Meta:
        model = TherapySession
        fields = ['child', 'practitioner', 'session_date', 'session_type', 'status', 'notes', 'recommendations']
        widgets = {
            'session_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'recommendations': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user and user.is_practitioner:
            # Restrict child choices to assigned children only
            self.fields['child'].queryset = user.assigned_children.exclude(status='CLOSED')
            # Hide practitioner field — will be set in view
            self.fields['practitioner'].widget = forms.HiddenInput()
            self.fields['practitioner'].required = False
        else:
            self.fields['child'].queryset = Child.objects.exclude(status='CLOSED')

    def clean_session_date(self):
        date = self.cleaned_data.get('session_date')
        if date:
            today = timezone.now().date()
            if (date - today).days > 30:
                raise forms.ValidationError(
                    'La date ne peut pas dépasser 30 jours dans le futur.'
                )
        return date

    def clean(self):
        cleaned = super().clean()
        child = cleaned.get('child')
        if child and child.status == 'CLOSED':
            raise forms.ValidationError('Impossible de créer une séance pour un enfant clôturé.')
        return cleaned
