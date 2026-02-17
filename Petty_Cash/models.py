import os
import datetime
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

def get_file_name(instance, filename):
    now_time = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    ext = filename.split('.')[-1].lower()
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
    is_submitted = models.BooleanField(default=False)
    is_rejected = models.BooleanField(default=False)
    remarks = models.TextField(null=True, blank=True)  
    rejection_comment = models.TextField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='rejected_expenses')

    class Meta:
        db_table = 'petty_cash_expense'
        indexes = [
            models.Index(fields=['created_at']),
            models.Index(fields=['user']),
            models.Index(fields=['ticket_amount']),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.amount} - {self.description}"


class ExpenseActionLog(models.Model):
    expense = models.ForeignKey('Expense', on_delete=models.CASCADE)
    action_type = models.CharField(max_length=20, choices=[
        ('CREATED', 'Created'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('UPDATED', 'Updated')
    ])
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    comments = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'petty_cash_expenseactionlog'


class AdminExpense(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    capital = models.DecimalField(max_digits=10, decimal_places=2)
    branch = models.CharField(max_length=255)
    date = models.DateField()
    description = models.TextField()
    remaining_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    available_balance = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    def save(self, *args, **kwargs):
        if self.remaining_amount is None:
            self.remaining_amount = self.capital
        if self.available_balance is None:
            self.available_balance = self.capital
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} - {self.date}"

    class Meta:
        db_table = 'petty_cash_adminexpense'


class BankAccount(models.Model):
    emp_code = models.CharField(max_length=100)
    mobile_number = models.CharField(max_length=20)
    account_number = models.CharField(max_length=50)
    ifsc_code = models.CharField(max_length=20)
    bank_name = models.CharField(max_length=100)
    bank_branch = models.CharField(max_length=100, null=True, blank=True)
    added_date = models.DateField()
    added_person_name = models.CharField(max_length=100, null=True, blank=True)
    branch_name = models.CharField(max_length=100, null=True, blank=True)
    branch_code = models.CharField(max_length=50, null=True, blank=True)

    def __str__(self):
        return self.emp_code

    class Meta:
        db_table = 'petty_cash_bankaccount'


class FiscalYearBudget(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    fiscal_year_start = models.DateField()
    fiscal_year_end = models.DateField()
    allocated_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    utilized_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    remaining_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        db_table = 'petty_cash_fiscalyearbudget'
        unique_together = ('user', 'fiscal_year_start')

    def __str__(self):
        return f"{self.user.username} - FY {self.fiscal_year_start.year}-{self.fiscal_year_end.year}"


# ============================================================================
# DAILY BALANCE MODELS - Account Statement Feature (FIXED - NO FOREIGN KEYS)
# ============================================================================

class DailyBranchBalance(models.Model):
    """
    Tracks daily opening and closing balances for each branch.
    This is used to generate the daily account statement report.
    
    Opening Balance = Previous day's closing balance
    Debit Amount = Head office allocations on this date
    Credit Amount = Approved expenses on this date
    Closing Balance = Opening + Debit - Credit
    """
    branch = models.CharField(
        max_length=255,
        help_text="Branch username"
    )
    statement_date = models.DateField(
        help_text="The date this balance record represents"
    )
    opening_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Opening balance (previous day's closing balance)"
    )
    debit_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Amount allocated by head office on this date"
    )
    credit_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Amount used by branch on this date (approved expenses)"
    )
    closing_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Closing balance = Opening + Debit - Credit"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_finalized = models.BooleanField(
        default=False,
        help_text="Whether EOD (End of Day) has been processed"
    )
    
    class Meta:
        db_table = 'petty_cash_dailybranchbalance'
        unique_together = ('branch', 'statement_date')
        ordering = ['-statement_date']
        indexes = [
            models.Index(fields=['branch', 'statement_date']),
            models.Index(fields=['statement_date']),
        ]
        verbose_name = "Daily Branch Balance"
        verbose_name_plural = "Daily Branch Balances"
    
    def __str__(self):
        return f"{self.branch} - {self.statement_date}"
    
    def calculate_closing_balance(self):
        """Calculate closing balance: Opening + Debit - Credit"""
        self.closing_balance = self.opening_balance + self.debit_amount - self.credit_amount
        return self.closing_balance
    
    def save(self, *args, **kwargs):
        """Auto-calculate closing balance before saving"""
        self.calculate_closing_balance()
        super().save(*args, **kwargs)


class BranchAccountStatement(models.Model):
    """
    Aggregated account statement for a branch across multiple dates.
    Used for generating the daily account statement report.
    """
    branch = models.CharField(
        max_length=255,
        help_text="Branch username"
    )
    statement_from_date = models.DateField(
        help_text="Statement period start date"
    )
    statement_to_date = models.DateField(
        help_text="Statement period end date"
    )
    total_opening_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Total opening balance for the period"
    )
    total_debit_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Total amount allocated during the period"
    )
    total_credit_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Total amount used during the period"
    )
    final_closing_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Final closing balance for the period"
    )
    generated_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'petty_cash_branchaccountstatement'
        ordering = ['-statement_to_date']
        verbose_name = "Branch Account Statement"
        verbose_name_plural = "Branch Account Statements"
    
    def __str__(self):
        return f"{self.branch} Statement: {self.statement_from_date} to {self.statement_to_date}"
    
    def calculate_final_closing_balance(self):
        """Calculate final closing balance"""
        self.final_closing_balance = self.total_opening_balance + self.total_debit_amount - self.total_credit_amount
        return self.final_closing_balance
    
    def save(self, *args, **kwargs):
        """Auto-calculate final closing balance before saving"""
        self.calculate_final_closing_balance()
        super().save(*args, **kwargs)


class EmailConfiguration(models.Model):
    """
    Stores email configuration for daily reports
    """
    email_host = models.CharField(max_length=255, default='smtp.gmail.com')
    email_port = models.IntegerField(default=587)
    email_use_tls = models.BooleanField(default=True)
    email_host_user = models.EmailField()
    email_host_password = models.CharField(max_length=255)
    
    # Recipients
    recipient_emails = models.TextField(
        help_text="Comma-separated email addresses"
    )
    
    # Report settings
    send_daily_report = models.BooleanField(default=True)
    report_time = models.TimeField(
        default='10:00:00',
        help_text="Time to send daily report (24-hour format)"
    )
    
    # Generation settings
    auto_generate_balances = models.BooleanField(default=True)
    generation_time = models.TimeField(
        default='00:00:00',
        help_text="Time to generate daily balances (24-hour format)"
    )
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'petty_cash_emailconfiguration'
        verbose_name = "Email Configuration"
        verbose_name_plural = "Email Configurations"
    
    def __str__(self):
        return f"Email Config - {self.email_host_user}"
    
    def get_recipient_list(self):
        """Returns list of recipient emails"""
        return [email.strip() for email in self.recipient_emails.split(',') if email.strip()]