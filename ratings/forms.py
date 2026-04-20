from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Branch, Employee, Rating, SupervisorRating


class ReportFilterForm(forms.Form):
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        label='From',
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        label='To',
    )
    branch = forms.ModelChoiceField(
        queryset=Branch.objects.all(),
        required=False,
        empty_label='All branches',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def clean(self):
        cleaned = super().clean()
        d_from = cleaned.get('date_from')
        d_to = cleaned.get('date_to')
        if d_from and d_to and d_from > d_to:
            raise forms.ValidationError('"From" date must be before "To" date.')
        return cleaned


class BranchForm(forms.ModelForm):
    class Meta:
        model = Branch
        fields = ('name', 'location', 'supervisor')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'supervisor': forms.Select(attrs={'class': 'form-select'}),
        }


class EmployeeForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = ('first_name', 'last_name', 'email', 'branch', 'position', 'hired_date', 'is_active')
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
            'position': forms.TextInput(attrs={'class': 'form-control'}),
            'hired_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class RatingForm(forms.ModelForm):
    class Meta:
        model = Rating
        fields = ('score', 'late', 'absent', 'good_performance', 'complaint', 'notes', 'date')
        widgets = {
            'score': forms.Select(choices=Rating.SCORE_CHOICES, attrs={'class': 'form-select'}),
            'late': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'absent': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'good_performance': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'complaint': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }


class DailyRatingRowForm(forms.ModelForm):
    """One row in the bulk daily rating table — no date field (fixed to today)."""

    class Meta:
        model = Rating
        fields = ('score', 'late', 'absent', 'good_performance', 'complaint', 'notes')
        widgets = {
            'score': forms.Select(choices=Rating.SCORE_CHOICES, attrs={'class': 'form-select form-select-sm'}),
            'late': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'absent': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'good_performance': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'complaint': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'notes': forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'Optional notes'}),
        }


class SupervisorRatingForm(forms.ModelForm):
    class Meta:
        model = SupervisorRating
        fields = ('score', 'notes', 'date')
        widgets = {
            'score': forms.Select(choices=SupervisorRating.SCORE_CHOICES, attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }


class SupervisorCreationForm(UserCreationForm):
    """
    Creates a User account and optionally assigns them as supervisor of a branch
    — all in one form submission.
    """
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )
    branch = forms.ModelChoiceField(
        # Only branches that have no supervisor yet
        queryset=Branch.objects.filter(supervisor__isnull=True),
        required=False,
        empty_label='— No branch assignment —',
        help_text='Assign this user as supervisor of the selected branch (optional).',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    is_staff = forms.BooleanField(
        required=False,
        label='Admin (staff) account',
        help_text='Staff accounts have full access to all data.',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2', 'is_staff')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Style Django's built-in password fields
        self.fields['password1'].widget.attrs['class'] = 'form-control'
        self.fields['password2'].widget.attrs['class'] = 'form-control'

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['first_name']
        user.last_name  = self.cleaned_data['last_name']
        user.email      = self.cleaned_data['email']
        user.is_staff   = self.cleaned_data.get('is_staff', False)
        if commit:
            user.save()
            branch = self.cleaned_data.get('branch')
            if branch:
                branch.supervisor = user
                branch.save()
        return user
