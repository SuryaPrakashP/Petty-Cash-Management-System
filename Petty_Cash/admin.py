from django.contrib import admin
from .models import Expense
from .models import AdminExpense
from .models import BankAccount



# Register your models here.
admin.site.register(Expense)
admin.site.register(AdminExpense)
admin.site.register(BankAccount)
