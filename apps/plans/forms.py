from django import forms
from .models import InterventionPlan


class InterventionPlanForm(forms.ModelForm):
    class Meta:
        model = InterventionPlan
        fields = ['child', 'objectives', 'start_date', 'end_date', 'status']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'objectives': forms.Textarea(attrs={'rows': 4}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_date')
        end = cleaned.get('end_date')
        if start and end and end <= start:
            raise forms.ValidationError('La date de fin doit être postérieure à la date de début.')
        return cleaned
