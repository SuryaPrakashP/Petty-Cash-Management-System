from django.contrib import admin
from django.urls import path
from Petty_Cash import views
from django.conf import settings
from django.conf.urls.static import static
from Petty_Cash.views import dash_view, entry_view, get_remaining_budget, history, save_expense,admin_entry,admin_history,branch_view,update_amount
from django.contrib.auth import views as auth_views
from Petty_Cash.views import get_current_fiscal_year_info, get_previous_fiscal_year_info, dash_view  # Import missing functions





urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/fiscal-year/current/', get_current_fiscal_year_info, name='get_current_fiscal_year_info'),
    path('api/fiscal-year/previous/', get_previous_fiscal_year_info, name='get_previous_fiscal_year_info'),
    path('home/', views.home, name='home'),
    path('update_amount/', views.update_amount, name='update_amount'),
    path('', views.login_page, name='login'),
    path('', auth_views.LoginView.as_view(), name='login'), 
    path('register/', views.register, name='register'),
    path('profile.html/', views.profile, name='profile'),
    path('dash_page/', dash_view, name='dash_view'),  # Use 'dash_view' as the name
    path('Entry.html', entry_view, name='entry_page'),
    path('history/', views.history, name='history'),
    path('save_expense/', save_expense, name='save_expense'),
    path('logout/', views.logout, name='logout'),
    path('admin_entry/',views.admin_entry,name='admin_entry'),
    path('admin_history/',views.admin_history,name='admin_history'),
    path('branch_page/', views.branch_view, name='branch_view'),  # Use 'dash_view' as the name
    path('update_amount/', views.update_amount, name='update_amount'),
    path('financialyear_approval/', views.financialyear_approval, name='financialyear_approval_page'),
    path('get_branch_name/', views.get_branch_name, name='get_branch_name'),
    path('reject_expense/', views.reject_expense, name='reject_expense'),
    path('AddAccDt/', views.AddAccDt, name='AddAccDt'),
    path('save-bank-account/', views.save_bank_account, name='save_bank_account'),
    path('BranchAccDt/', views.BranchAccDt, name='BranchAccDt'),
    path('bank-account-details/', views.bank_account_details, name='bank-account-details'),
    path('DetailReport/', views.DetailReport, name='DetailReport'),
    path('expenses-details/', views.list_expenses, name='expenses-details'),
    path('get_remaining_budget/', get_remaining_budget, name='get_remaining_budget'),
    path('generate_eod_balances/', views.generate_eod_balances, name='generate_eod_balances'),
path('api/account-statement/', views.generate_account_statement_report, name='generate_account_statement_report'),
path('download_account_statement/', views.download_account_statement_excel, name='download_account_statement_excel'),
path('account_statement/', views.view_account_statement, name='view_account_statement'),
    

]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
