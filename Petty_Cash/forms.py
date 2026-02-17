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
    bill = forms.FileField(
        label='Receipt',
        widget=forms.FileInput(attrs={'accept': 'image/*,application/pdf'})
    )

    class Meta:
        model = Expense
        fields = ['amount', 'description', 'category', 'bill', 'billdate', 'remarks']

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is None or amount <= 0:
            raise forms.ValidationError("Amount must be greater than 0.")
        return amount

    def clean_remarks(self):
        remarks = self.cleaned_data.get('remarks')
        if not remarks or not remarks.strip():
            raise forms.ValidationError("Remarks are required.")
        return remarks


    

import datetime  

class AdminExpenseForm(forms.ModelForm):  
    branch = forms.ChoiceField(choices=[], widget=forms.Select(attrs={'class': 'form-control'}))  
    description = forms.CharField(widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}))  

    def __init__(self, *args, **kwargs):  
        super().__init__(*args, **kwargs)  
        
        # Populate branch choices  
        regular_users = User.objects.filter(is_staff=False)  
        choices = [('', 'Please select branch')]  
        choices += [(user.username, user.username) for user in regular_users]  
        self.fields['branch'].choices = choices  

        # Set default date to today  
        today = datetime.date.today()  
        today_str = today.strftime('%Y-%m-%d')  
        self.fields['date'].initial = today_str  

        # Set 'min' and 'max' attributes to restrict date picker  
        first_day_of_month = today.replace(day=1)  
        first_day_str = first_day_of_month.strftime('%Y-%m-%d')  

        # Update date widget attrs for client-side restriction  
        self.fields['date'].widget.attrs.update({  
            'type': 'date',  
            'class': 'form-control',  
            'min': first_day_str,  
            'max': today_str,  
        })  

    def clean_date(self):  
        date_value = self.cleaned_data['date']  
        today = datetime.date.today()  
        first_day_of_month = today.replace(day=1)  

        # Validate the date is within current month and up to today  
        if date_value < first_day_of_month:  
            raise forms.ValidationError("Date cannot be before the first day of the current month.")  
        if date_value > today:  
            raise forms.ValidationError("Date cannot be after today.")  
        return date_value  

    def clean_capital(self):  
        data = self.cleaned_data['capital']  
        if data is None:  
            raise forms.ValidationError("Amount is required.")  
        if data == 0:  
            raise forms.ValidationError("Amount must be greater than zero.")  
        return data  

    class Meta:  
        model = AdminExpense  
        fields = ['capital', 'branch', 'date', 'description']  
        widgets = {
    'date': forms.DateInput(attrs={
        'type': 'date',
        'class': 'form-control',
    }),
    'capital': forms.TextInput(attrs={  # Changed from NumberInput to TextInput
        'class': 'form-control',
        'placeholder': 'Enter amount',
        'oninput': "this.value=this.value.replace(/\\D/g,'')",  # Allow only digits
        'min': '1'  # You can keep this or handle it in `clean_capital`
    }),
 
        }  
        labels = {  
            'capital': 'Amount',  
        }  