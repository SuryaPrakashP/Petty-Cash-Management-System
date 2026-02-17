import datetime
from django.contrib.auth.forms import UserCreationForm
from django import forms
from .models import Expense, AdminExpense
from django.contrib.auth.models import User
from django.contrib.auth import get_user_model

User = get_user_model()

class CreateUserForm(UserCreationForm):
    branch_code = forms.CharField(required=True, label="Branch Code")
    branch_name = forms.CharField(required=True, label="Branch Name")
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ['branch_name', 'branch_code', 'email', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super(CreateUserForm, self).__init__(*args, **kwargs)
        self.fields['branch_name'].label = "Branch Name"  # Corrected field name
        self.fields['branch_code'].label = "Branch Code"  # Corrected field name

    def save(self, commit=True):
        user = super(CreateUserForm, self).save(commit=False)
        user.username = self.cleaned_data["branch_name"]  # Repurposing username for branch name
        user.first_name = self.cleaned_data["branch_code"]  # Repurposing first_name for branch code
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user

class ExpenseForm(forms.ModelForm):
    bill = forms.FileField(label='Receipt', widget=forms.FileInput(attrs={'accept': 'image/*,application/pdf'}))
    class Meta:
        model = Expense
        fields = ['amount', 'description', 'category', 'bill','billdate']

class AdminExpenseForm(forms.ModelForm):
    branch = forms.ChoiceField(choices=[], widget=forms.Select(attrs={'class': 'form-control'}))
    description = forms.CharField(widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}))  # Adjust the rows attribute as needed

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Populate the branch choices with usernames of regular users
        regular_users = User.objects.filter(is_staff=False)
        choices = [('', 'Please select branch')]  # Add default option
        choices += [(user.username, user.username) for user in regular_users]
        self.fields['branch'].choices = choices
    
        # # Set minimum and maximum date range for the date field
        # today = datetime.date.today()
        # first_day_of_month = today.replace(day=1)
        # last_day_of_month = today.replace(day=1, month=today.month+1) - datetime.timedelta(days=1)
        # self.fields['date'].widget.attrs['min'] = first_day_of_month.strftime('%Y-%m-%d')
        # self.fields['date'].widget.attrs['max'] = last_day_of_month.strftime('%Y-%m-%d')

    class Meta:
        model = AdminExpense
        fields = ['capital', 'branch', 'date', 'description']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }
        labels = {
            'capital': 'Amount',
        }