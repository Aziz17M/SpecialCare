from django import forms
from django.utils import timezone
from .models import Child, NeedType


class ChildForm(forms.ModelForm):
    needs = forms.ModelMultipleChoiceField(
        queryset=NeedType.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        label='Besoins',
        help_text='Sélectionnez au moins un besoin.',
    )

    class Meta:
        model = Child
        fields = [
            'first_name', 'last_name', 'date_of_birth', 'gender',
            'governorate', 'needs', 'assigned_practitioners', 'status', 'notes',
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_needs(self):
        needs = self.cleaned_data.get('needs')
        if not needs:
            raise forms.ValidationError('Au moins un type de besoin est requis.')
        return needs

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        if dob:
            today = timezone.now().date()
            age_years = (today - dob).days / 365.25
            if age_years < 0 or age_years > 18:
                raise forms.ValidationError("L'enfant doit avoir entre 0 et 18 ans.")
        return dob
