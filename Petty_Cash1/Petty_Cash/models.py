# Petty_Cash/models.py
import os
import datetime
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


def get_file_name(instance, filename):
    now_time = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    ext = filename.split('.')[-1].lower()  # Get the file extension
    new_filename = "%s.%s" % (now_time, ext)
    if ext in ['jpg', 'jpeg', 'png', 'gif']:
        return os.path.join('bill_images/', new_filename)
    elif ext == 'pdf':
        return os.path.join('bill_pdfs/', new_filename)
    else:
        raise ValueError("Unsupported file format")
            
class Expense(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    bill = models.ImageField(upload_to=get_file_name, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    status = models.CharField(max_length=100, null=True, blank=True)
    ticket_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    billdate = models.DateField(null=True)
   

    def _str_(self):
        return f"{self.user.username} - {self.amount} - {self.description}"

class AdminExpense(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    capital = models.DecimalField(max_digits=10, decimal_places=2)
    branch = models.CharField(max_length=255)
    date = models.DateField()
    description = models.TextField()
    remaining_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    

    def __str__(self):
        return f"{self.user.username} - {self.date}"

class BankAccount(models.Model):
    emp_code = models.CharField(max_length=100)
    mobile_number = models.CharField(max_length=20)
    account_number = models.CharField(max_length=50)
    ifsc_code = models.CharField(max_length=20)
    bank_name = models.CharField(max_length=100)
    bank_branch = models.CharField(max_length=100,null=True, blank=True)
    added_date = models.DateField()
    added_person_name = models.CharField(max_length=100,null=True, blank=True)
    branch_name = models.CharField(max_length=100,null=True, blank=True)
    branch_code = models.CharField(max_length=50,null=True, blank=True)

    def __str__(self):
        return self.emp_code