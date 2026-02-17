# views.py
from decimal import Decimal
import os
from django.shortcuts import render, redirect
from .models import FiscalYearBudget
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .forms import CreateUserForm, ExpenseForm, AdminExpenseForm
from django.contrib import messages
from django.contrib.auth import authenticate, login
from .models import BankAccount, Expense, AdminExpense
from django.http import JsonResponse
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_protect
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout, Field, Submit
from django.views.decorators.http import require_http_methods
from datetime import date, datetime 
from django.forms.models import model_to_dict
from django.db.models import Q
from django.db import models
from itertools import chain
from django.db.models import Sum
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.utils.timezone import now, timedelta
import json
from django.db import transaction
from datetime import date, datetime
import datetime
from datetime import date
from datetime import datetime
from django.db.models import Sum, Min, Max
from time import timezone
import datetime
from datetime import date, datetime, timedelta
from django.contrib.auth import logout as django_logout
from django.views.decorators.clickjacking import xframe_options_exempt
from django.core.exceptions import ObjectDoesNotExist
from decimal import Decimal
from django.db.models import Sum, Q
from datetime import timedelta, date, datetime
from .models import DailyBranchBalance, BranchAccountStatement, AdminExpense, Expense
from django.http import HttpResponse
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from django.utils import timezone




def home(request):
    return render(request, "home.html")

def AddAccDt(request):
    return render(request, "BranchAccDt.html")

def BranchAccDt(request):
    return render(request, "BanckDtPage.html")

def DetailReport(request):
    regular_users = User.objects.filter(is_staff=False)
    return render(request, "DetailReport.html", {'regular_users': regular_users})

def logout(request):
    django_logout(request)
    return redirect('login') 

@csrf_protect
def login_page(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        first_name = request.POST.get('first_name', '').strip()

        # Validate input fields are not empty
        if not username or not password or not first_name:
            messages.error(request, 'All fields are required. Please fill in all details.')
            return render(request, 'login.html', {'login_error': True})

        # First, check if the username exists
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            messages.error(request, 'Branch name not found. Please check and try again.')
            return render(request, 'login.html', {'login_error': True})

        # Authenticate the user
        authenticated_user = authenticate(request, username=username, password=password)
        
        if authenticated_user is not None:
            # Check first name (branch code) match
            if authenticated_user.first_name.strip() != first_name:
                messages.error(request, 'Branch code does not match. Please verify your branch code.')
                return render(request, 'login.html', {'login_error': True})
            
            # Successful login
            login(request, authenticated_user)
            messages.success(request, 'Login successful!')
            return redirect('dash_view')
        else:
            # Password is incorrect
            messages.error(request, 'Incorrect password. Please try again.')
            return render(request, 'login.html', {'login_error': True})

    # GET request
    return render(request, 'login.html')

@login_required(login_url='login')
def financialyear_approval(request):
    # Only allow admin/staff access
    if not request.user.is_staff:
        messages.error(request, "You don't have permission to access this page.")
        return redirect('dash_view')
    
    # Get previous and current fiscal year dates
    current_start, current_end = get_current_fiscal_year()
    prev_start = date(current_start.year - 1, 4, 1)
    prev_end = date(current_start.year, 3, 31)
    
    # Get all regular users (non-staff)
    regular_users = User.objects.filter(is_staff=False)
    
    # Collect previous fiscal year data for all branches
    branches_data = []
    for user in regular_users:
        # Get admin expenses for previous fiscal year
        prev_admin_expenses = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[prev_start, prev_end]
        )
        
        allocated = prev_admin_expenses.aggregate(Sum('capital'))['capital__sum'] or 0
        
        # Get utilized amount for previous fiscal year
        utilized = Expense.objects.filter(
            user=user,
            created_at__range=[prev_start, prev_end]
        ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
        
        # Calculate remaining amount
        remaining = allocated - utilized
        
        # Get any already-approved transfers for the current fiscal year
        already_approved = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[current_start, current_end],
            description__contains="Carried forward from previous fiscal year"
        ).aggregate(Sum('capital'))['capital__sum'] or 0
        
        # Check if this branch has any allocations in the current fiscal year
        # If they do, they've already started the new fiscal year
        has_current_allocations = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[current_start, current_end]
        ).exists()
        
        branches_data.append({
            'username': user.username,
            'allocated': allocated,
            'utilized': utilized,
            'remaining': remaining,
            'already_approved': already_approved,
            'has_current_allocations': has_current_allocations,
            # Only allow approval if there's a remaining amount and it hasn't been approved yet
            'can_approve': remaining > 0 and already_approved == 0
        })
    
    # Handle form submission for single branch approval
    if request.method == 'POST':
        # Get the single selected branch and approval date
        branch_username = request.POST.get('selected_branch')
        approval_date = request.POST.get('approval_date')
        
        try:
            # Convert approval_date to date object
            approval_date = datetime.strptime(approval_date, '%Y-%m-%d').date()
            
            # Validate approval date is within current fiscal year
            if not (current_start <= approval_date <= current_end):
                messages.error(request, f"Approval date must be within the current fiscal year ({current_start} to {current_end})")
                return render(request, 'financialyear_approval.html', {
                    'branches_data': branches_data,
                    'prev_financial_year': f"{prev_start.year}-{prev_end.year}",
                    'current_financial_year': f"{current_start.year}-{current_end.year}"
                })
            
            # Find the branch data
            branch_data = next((b for b in branches_data if b['username'] == branch_username), None)
            
            if branch_data and branch_data['remaining'] > 0 and branch_data['can_approve']:
                with transaction.atomic():
                    # Create new admin expense record to allocate the remaining amount
                    AdminExpense.objects.create(
                        user=request.user,
                        capital=branch_data['remaining'],
                        branch=branch_username,
                        date=approval_date,
                        description=f"Carried forward from previous fiscal year {prev_start.year}-{prev_end.year}",
                        remaining_amount=branch_data['remaining'],
                        available_balance=branch_data['remaining']  # Set initial available balance
                    )
                    
                    # Update or create FiscalYearBudget for the new fiscal year
                    try:
                        branch_user = User.objects.get(username=branch_username)
                        # Get existing fiscal year budget record if any
                        fiscal_budget = FiscalYearBudget.objects.get(
                            user=branch_user,
                            fiscal_year_start=current_start
                        )
                        
                        # Update existing budget
                        fiscal_budget.allocated_amount += branch_data['remaining']
                        fiscal_budget.remaining_amount = fiscal_budget.allocated_amount - fiscal_budget.utilized_amount
                        fiscal_budget.save()
                        
                    except (User.DoesNotExist, FiscalYearBudget.DoesNotExist):
                        # Create new fiscal year budget if user exists but no budget record
                        if User.objects.filter(username=branch_username).exists():
                            branch_user = User.objects.get(username=branch_username)
                            FiscalYearBudget.objects.create(
                                user=branch_user,
                                fiscal_year_start=current_start,
                                fiscal_year_end=current_end,
                                allocated_amount=branch_data['remaining'],
                                utilized_amount=0,
                                remaining_amount=branch_data['remaining']
                            )
                
                messages.success(request, f"Budget for branch '{branch_username}' has been successfully carried forward to the new fiscal year.")
            else:
                if branch_data['remaining'] <= 0:
                    messages.error(request, f"Cannot approve branch '{branch_username}'. No remaining budget available.")
                elif branch_data['already_approved'] > 0:
                    messages.error(request, f"Cannot approve branch '{branch_username}'. Budget has already been carried forward.")
                else:
                    messages.error(request, f"Cannot approve branch '{branch_username}'. An unknown error occurred.")
                
            # Fix: Use correct URL name 'financialyear_approval_page' instead of 'financialyear_approval'
            return redirect('financialyear_approval_page')
            
        except Exception as e:
            messages.error(request, f"Error processing approval: {str(e)}")
            # Fix: Use correct URL name here too
            return redirect('financialyear_approval_page')
    
    return render(request, 'financialyear_approval.html', {
        'branches_data': branches_data,
        'prev_financial_year': f"{prev_start.year}-{prev_end.year}",
        'current_financial_year': f"{current_start.year}-{current_end.year}"
    })



@login_required(login_url='login')
def register(request):
    if request.method == 'POST':
        form = CreateUserForm(request.POST)
        if form.is_valid():
            # Save the form and create the user
            user = form.save()
            
            # Try to get the branch name from the form
            # Adjust the field name based on your actual form structure
            branch_name = form.cleaned_data.get('branch_name', 'Unknown Branch')
            
            # If branch_name is not in cleaned_data, try to get it from the form instance
            if not branch_name or branch_name == 'Unknown Branch':
                try:
                    branch_name = form.instance.branch_name if hasattr(form.instance, 'branch_name') else 'Unknown Branch'
                except:
                    branch_name = 'Unknown Branch'
            
            # Create a more informative success message
            messages.success(request, f'Branch user for "{branch_name}" successfully created!')
            
            # Reset the form to clear input fields
            form = CreateUserForm()
        else:
            # If form is invalid, show warning message
            messages.warning(request, 'Invalid form submission. Please check the details.')
    else:
        form = CreateUserForm()

    return render(request, 'register.html', {'form': form})


@login_required
@require_http_methods(["POST"])
def reject_expense(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'Unauthorized'}, status=403)
    
    data = json.loads(request.body)
    expense_id = data.get('expense_id')
    
    try:
        expense = Expense.objects.get(id=expense_id)
        expense.is_rejected = True
        expense.save()
        
        return JsonResponse({'success': True})
    except Expense.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Expense not found'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)
    

# Add this function to views.py
# Add this function to views.py
def get_current_fiscal_year():
    """
    Gets the current fiscal year start and end dates
    Fiscal year runs from April 1 to March 31
    """
    today = date.today()
    
    if today.month < 4:
        # Fiscal year April 1 of previous year to March 31 of current year
        start_date = date(today.year - 1, 4, 1)
        end_date = date(today.year, 3, 31)
    else:
        # Fiscal year April 1 of current year to March 31 of next year
        start_date = date(today.year, 4, 1)
        end_date = date(today.year + 1, 3, 31)
    
    return start_date, end_date





# Add to views.py - function to check budget availability by fiscal year
def check_fiscal_year_budget(user, amount_requested):
    """
    Checks if a user has enough budget for the current fiscal year.
    Returns a tuple: (bool success, str message, decimal remaining_amount)
    """
    start_date, end_date = get_current_fiscal_year()
    
    try:
        # Get latest admin allocation for this user in the current fiscal year
        admin_expense = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[start_date, end_date]
        ).aggregate(
            total_allocated=models.Sum('capital')
        )['total_allocated'] or 0
        
        # Get total utilized amount in the current fiscal year
        utilized_amount = Expense.objects.filter(
            user=user,
            created_at__range=[start_date, end_date],
            status='Approved'  # Only count approved expenses
        ).aggregate(
            total_used=models.Sum('ticket_amount')
        )['total_used'] or 0
        
        # Calculate remaining amount for the current fiscal year
        remaining_amount = admin_expense - utilized_amount
        
        # Check if there's enough budget
        if admin_expense == 0:
            return False, f"No budget allocated for fiscal year {start_date.year}-{end_date.year}", 0
        elif amount_requested > remaining_amount:
            return False, f"Insufficient budget. Your remaining budget for fiscal year {start_date.year}-{end_date.year} is ₹{remaining_amount}", remaining_amount
        else:
            return True, f"Budget available: ₹{remaining_amount}", remaining_amount
            
    except Exception as e:
        return False, f"Error checking budget: {str(e)}", 0

 
    
@login_required(login_url='login')
def dash_view(request):
    user = request.user
    context = {}  # Define the context variable here

    # Get available fiscal years
    available_fiscal_years = get_available_fiscal_years(user)
    
    # Get selected fiscal year from request, or use current fiscal year as default
    current_start, current_end = get_current_fiscal_year()
    default_fiscal_year = f"{current_start.year}-{current_end.year}"
    selected_fiscal_year = request.GET.get('fiscal_year', default_fiscal_year)
    
    # Parse selected fiscal year
    try:
        start_year, end_year = selected_fiscal_year.split('-')
        start_date = date(int(start_year), 4, 1)
        end_date = date(int(end_year), 3, 31)
    except (ValueError, AttributeError):
        # Fall back to current fiscal year if there's an error
        start_date, end_date = current_start, current_end
        selected_fiscal_year = default_fiscal_year
    
    # Get previous fiscal year
    prev_start = date(start_date.year - 1, 4, 1)
    prev_end = date(start_date.year, 3, 31)

    context['available_fiscal_years'] = available_fiscal_years
    context['selected_fiscal_year'] = selected_fiscal_year
    
    # Initialize previous year data
    prev_year_data = {
        'allocated': 0,
        'utilized': 0,
        'remaining': 0
    }
    
    # Get previous fiscal year data
    if user.is_staff:
        # Staff user logic for previous year
        prev_admin_expenses = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[prev_start, prev_end]
        )
        
        prev_year_data['allocated'] = prev_admin_expenses.aggregate(Sum('capital'))['capital__sum'] or 0
        
        prev_year_data['utilized'] = Expense.objects.filter(
            user__is_staff=True,
            created_at__range=[prev_start, prev_end]
        ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
        
        prev_year_data['remaining'] = prev_year_data['allocated'] - prev_year_data['utilized']
    else:
        # Non-staff user logic for previous year
        prev_admin_expenses = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[prev_start, prev_end]
        )
        
        prev_year_data['allocated'] = prev_admin_expenses.aggregate(Sum('capital'))['capital__sum'] or 0
        
        prev_year_data['utilized'] = Expense.objects.filter(
            user=user,
            created_at__range=[prev_start, prev_end]
        ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
        
        prev_year_data['remaining'] = prev_year_data['allocated'] - prev_year_data['utilized']
    
    # Calculate branch_summary for the selected fiscal year
    branch_summary = []
    for branch_user in User.objects.filter(is_staff=False):
        admin_expense = AdminExpense.objects.filter(
            branch=branch_user.username,
            date__range=[start_date, end_date]
        ).aggregate(Sum('capital'))['capital__sum'] or 0
        
        utilized_amount = Expense.objects.filter(
            user=branch_user,
            created_at__range=[start_date, end_date]
        ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
        
        remaining_amount = admin_expense - utilized_amount
        
        branch_summary.append({
            'branch_username': branch_user.username,
            'allocated_amount': admin_expense,
            'utilized_amount': utilized_amount,
            'remaining_amount': remaining_amount
        })

    # Calculate total number of users
    total_users = User.objects.filter(is_staff=False).count()
    
    # Continue with existing functionality for selected fiscal year...
    if user.is_staff:
        # Admin user - Apply fiscal year filtering
        admin_expenses_in_year = AdminExpense.objects.filter(
            date__range=[start_date, end_date]
        )

        # Calculate total capital amount for the selected fiscal year
        total_capital_amount = admin_expenses_in_year.aggregate(Sum('capital'))['capital__sum'] or 0

        # Count unique branches for the selected fiscal year
        unique_branch_count = admin_expenses_in_year.values('branch').distinct().count()

        # Get admin expense for the current user's branch in the selected fiscal year
        admin_expense = admin_expenses_in_year.filter(
            branch=user.username
        ).first()

        # Calculate utilized amount within the selected fiscal year
        utilized_amount = Expense.objects.filter(
            user__is_staff=True, 
            created_at__range=[start_date, end_date]
        ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
        
        # If no admin expense for this year, set both utilized and remaining amount to 0
        if not admin_expense:
            utilized_amount = 0
            remaining_amount = 0
        else:
            # Calculate remaining amount
            remaining_amount = admin_expense.capital - utilized_amount
            
        context = {
            'username': user.username,
            'total_capital_amount': total_capital_amount,
            'allocated_capital': admin_expense.capital if admin_expense else 0,
            'unique_branch_count': unique_branch_count,
            'utilized_amount': utilized_amount,
            'remaining_amount': remaining_amount,
            'branch_summary': branch_summary,
            'total_users': total_users,
            'financial_year': f"{start_date.year}-{end_date.year}",
            'prev_year_data': prev_year_data,
            'prev_financial_year': f"{prev_start.year}-{prev_end.year}",
            'available_fiscal_years': available_fiscal_years,
            'selected_fiscal_year': selected_fiscal_year,
            'is_current_fiscal_year': (start_date, end_date) == get_current_fiscal_year()
        }
    else:
        # Non-staff user logic for selected fiscal year
        admin_expenses_in_year = AdminExpense.objects.filter(
            branch=user.username,
            date__range=[start_date, end_date]
        )

        # Calculate allocated capital for the selected fiscal year
        allocated_capital = admin_expenses_in_year.aggregate(Sum('capital'))['capital__sum'] or 0
        
        # Calculate utilized amount within the selected fiscal year
        utilized_by_branch = Expense.objects.filter(
            user=user, 
            created_at__range=[start_date, end_date]
        ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
        
        # If no allocation, set utilized amount to 0
        if allocated_capital == 0:
            utilized_by_branch = 0

        # Calculate remaining amount, ensuring it's 0 if no allocation exists
        remaining_amount = allocated_capital - utilized_by_branch if allocated_capital > 0 else 0

        context = {
            'username': user.username,
            'allocated_capital': allocated_capital,
            'utilized_by_branch': utilized_by_branch,
            'remaining_amount': remaining_amount,
            'financial_year': f"{start_date.year}-{end_date.year}",
            'prev_year_data': prev_year_data,
            'prev_financial_year': f"{prev_start.year}-{prev_end.year}",
            'branch_summary': branch_summary,
            'total_users': total_users,
            'available_fiscal_years': available_fiscal_years,
            'selected_fiscal_year': selected_fiscal_year,
            'is_current_fiscal_year': (start_date, end_date) == get_current_fiscal_year()
        }

    # Fetch latest expenses within the selected fiscal year
    latest_expenses = Expense.objects.filter(
        user=user, 
        created_at__range=[start_date, end_date]
    ).order_by('-created_at')[:8]
    context['latest_expenses'] = latest_expenses

    # POST handling logic remains the same...

    return render(request, 'Dash.html', context)

def get_available_fiscal_years(user):
    """
    Gets a list of fiscal years that have data for this user
    Returns a list of dictionaries with start_year and end_year
    """
    # Get the earliest and latest dates from AdminExpense
    if user.is_staff:
        earliest_date = AdminExpense.objects.aggregate(earliest=Min('date'))['earliest']
        latest_date = AdminExpense.objects.aggregate(latest=Max('date'))['latest']
    else:
        earliest_date = AdminExpense.objects.filter(branch=user.username).aggregate(earliest=Min('date'))['earliest']
        latest_date = AdminExpense.objects.filter(branch=user.username).aggregate(latest=Max('date'))['latest']
    
    # If no data exists, return only the current fiscal year
    if not earliest_date or not latest_date:
        current_start, current_end = get_current_fiscal_year()
        return [{'start_year': current_start.year, 'end_year': current_end.year, 'fiscal_year': f"{current_start.year}-{current_end.year}"}]
    
    # Determine the fiscal year of the earliest date
    if earliest_date.month < 4:
        earliest_fiscal_start_year = earliest_date.year - 1
    else:
        earliest_fiscal_start_year = earliest_date.year
    
    # Determine the fiscal year of the latest date
    if latest_date.month < 4:
        latest_fiscal_start_year = latest_date.year - 1
    else:
        latest_fiscal_start_year = latest_date.year
    
    # Get current fiscal year
    current_start, current_end = get_current_fiscal_year()
    current_fiscal_start_year = current_start.year
    
    # Ensure we include at least the current fiscal year
    latest_fiscal_start_year = max(latest_fiscal_start_year, current_fiscal_start_year)
    
    # Generate list of fiscal years
    fiscal_years = []
    for year in range(earliest_fiscal_start_year, latest_fiscal_start_year + 1):
        fiscal_years.append({
            'start_year': year,
            'end_year': year + 1,
            'fiscal_year': f"{year}-{year + 1}"
        })
    
    # Sort newest to oldest
    fiscal_years.reverse()
    
    return fiscal_years


# Add these functions to views.py
@login_required(login_url='login')
def get_current_fiscal_year_info(request):
    """
    API endpoint to get the current fiscal year budget information
    """
    user = request.user
    start_date, end_date = get_current_fiscal_year()
    
    # Get budget information for the current fiscal year
    admin_expenses = AdminExpense.objects.filter(
        branch=user.username,
        date__range=[start_date, end_date]
    )
    
    allocated_capital = admin_expenses.aggregate(Sum('capital'))['capital__sum'] or 0
    
    utilized_amount = Expense.objects.filter(
        user=user, 
        created_at__range=[start_date, end_date]
    ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
    
    # Calculate remaining amount
    remaining_amount = allocated_capital - utilized_amount if allocated_capital > 0 else 0
    
    return JsonResponse({
        'success': True,
        'fiscal_year': f"{start_date.year}-{end_date.year}",
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'allocated_capital': float(allocated_capital),
        'utilized_amount': float(utilized_amount),
        'remaining_amount': float(remaining_amount),
    })

@login_required(login_url='login')
def get_previous_fiscal_year_info(request):
    """
    API endpoint to get the previous fiscal year budget information
    """
    user = request.user
    current_start, current_end = get_current_fiscal_year()
    
    # Calculate previous fiscal year dates
    if current_start.month == 4:  # We're in a new fiscal year starting April
        prev_start = datetime.date(current_start.year - 1, 4, 1)
        prev_end = datetime.date(current_start.year, 3, 31)
    else:  # We're in fiscal year that started last calendar year
        prev_start = datetime.date(current_start.year - 2, 4, 1)
        prev_end = datetime.date(current_start.year - 1, 3, 31)
    
    # Get budget information for the previous fiscal year
    admin_expenses = AdminExpense.objects.filter(
        branch=user.username,
        date__range=[prev_start, prev_end]
    )
    
    allocated_capital = admin_expenses.aggregate(Sum('capital'))['capital__sum'] or 0
    
    utilized_amount = Expense.objects.filter(
        user=user, 
        created_at__range=[prev_start, prev_end]
    ).aggregate(Sum('ticket_amount'))['ticket_amount__sum'] or 0
    
    # Calculate remaining amount
    remaining_amount = allocated_capital - utilized_amount if allocated_capital > 0 else 0
    
    return JsonResponse({
        'success': True,
        'fiscal_year': f"{prev_start.year}-{prev_end.year}",
        'start_date': prev_start.strftime('%Y-%m-%d'),
        'end_date': prev_end.strftime('%Y-%m-%d'),
        'allocated_capital': float(allocated_capital),
        'utilized_amount': float(utilized_amount),
        'remaining_amount': float(remaining_amount),
        'is_expired': True,  # Previous fiscal year budget is always expired
    })


@xframe_options_exempt
@login_required(login_url='login')
def entry_view(request):
    is_admin = request.user.is_staff
    remaining_budget = None
    available_balance = None
    
    if request.method == 'POST':
        if is_admin:
            form = AdminExpenseForm(request.POST)
        else:
            form = ExpenseForm(request.POST, request.FILES)
            
        if form.is_valid():
            expense = form.save(commit=False)
            expense.user = request.user
            expense.remarks = request.POST.get('remarks', '')
            
            if is_admin:
                # Additional logic for AdminExpense fields
                expense.capital = form.cleaned_data.get('capital')
                expense.branch = form.cleaned_data.get('branch')
                expense.date = form.cleaned_data.get('date')
                expense.description = form.cleaned_data.get('description')
                
                # Check if there's an existing expense for this branch
                try:
                    # Get the latest allocation for this branch
                    existing_expense = AdminExpense.objects.filter(
                        branch=expense.branch
                    ).latest('date')
                    
                    # Add new allocation to existing available_balance
                    # If available_balance is None, use 0
                    existing_balance = existing_expense.available_balance or Decimal('0')
                    expense.available_balance = existing_balance + expense.capital
                    
                except AdminExpense.DoesNotExist:
                    # No existing record, set initial values
                    expense.available_balance = expense.capital
                
                # Set remaining_amount to equal capital for this allocation record
                expense.remaining_amount = expense.capital
            else:
                # Check if user has enough budget before saving
                try:
                    amount = Decimal(str(form.cleaned_data.get('amount')))
                    
                    admin_expense = AdminExpense.objects.filter(
                        branch=request.user.username
                    ).latest('date')
                    
                    # Initialize available_balance if it's None
                    if admin_expense.available_balance is None:
                        admin_expense.available_balance = admin_expense.capital
                        admin_expense.save()
                    
                    available_balance = admin_expense.available_balance
                    
                    # Check if there's enough budget
                    if amount > available_balance:
                        messages.error(request, f'Insufficient budget. Your available balance is ₹{available_balance}')
                        return redirect('entry')
                    elif available_balance <= Decimal('0'):
                        messages.error(request, 'Your budget is depleted. You cannot make any more entries until additional budget is allocated.')
                        return redirect('entry')
                    
                    # Deduct the amount from the available balance
                    admin_expense.available_balance -= amount
                    admin_expense.save()
                    
                    # Also update the expense status
                    expense.status = 'Pending'  # Set status to pending for admin approval
                    
                except AdminExpense.DoesNotExist:
                    messages.error(request, 'No budget allocated for you yet.')
                    return redirect('entry')
            
            # Save the expense record
            expense.save()
            messages.success(request, 'Expense details saved successfully!')
            return redirect('history')
        else:
            messages.error(request, 'Invalid form submission. Please check the details.')
    else:
        if is_admin:
            form = AdminExpenseForm()
        else:
            form = ExpenseForm()
            # Get available balance for display
            try:
                admin_expense = AdminExpense.objects.filter(
                    branch=request.user.username
                ).latest('date')
                
                # Initialize available_balance if it's None
                if admin_expense.available_balance is None:
                    admin_expense.available_balance = admin_expense.capital
                    admin_expense.save()
                
                available_balance = admin_expense.available_balance
                
                # If budget is depleted, show a message
                if available_balance <= Decimal('0'):
                    messages.warning(request, 'Your budget is depleted. You cannot make any more entries until additional budget is allocated.')
            except AdminExpense.DoesNotExist:
                available_balance = None
    
    context = {'form': form}
    if not is_admin:
        context['available_balance'] = available_balance
    
    return render(request, 'admin_entry.html' if is_admin else 'Entry.html', context)


    # Add this to your models.py
class UserBudget(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    allocated_amount = models.DecimalField(max_digits=10, decimal_places=2)
    remaining_amount = models.DecimalField(max_digits=10, decimal_places=2)
    
    def __str__(self):
        return f"{self.user.username} - Allocated: {self.allocated_amount}, Remaining: {self.remaining_amount}"

def update_expense(request):
    if request.method == "POST":
        expense_id = request.POST.get("expense_id")
        remarks = request.POST.get("remarks")
        
        try:
            expense = Expense.objects.get(pk=expense_id)
            expense.remarks = remarks  # Ensure the value is assigned
            expense.save()
            print(f"Saved Remarks: {expense.remarks}")  # Debugging
            return JsonResponse({"success": True})
        except Expense.DoesNotExist:
            return JsonResponse({"success": False, "error": "Expense not found"})


@login_required(login_url='login')
def history(request):
    if request.user.is_authenticated:
        if request.user.is_staff:
            admin_expenses = AdminExpense.objects.filter(user=request.user)
            expenses = [
                {
                    'description': admin_expense.description,
                    'capital': admin_expense.capital,
                    'branch': admin_expense.branch,
                    'date': admin_expense.date,
                }
                for admin_expense in admin_expenses
            ]
        else:
            user_expenses = Expense.objects.filter(user=request.user)
            expenses = [
                {
                    'id': expense.id,
                    'amount': expense.amount,
                    'description': expense.description,
                    'category': expense.category,
                    'created_at': expense.created_at,
                    'allocated_accounts': expense.ticket_amount,
                    'ticket_amount': expense.ticket_amount,
                    'bill': expense.bill,
                    'is_rejected': expense.is_rejected,
                    'rejection_comment': expense.rejection_comment if hasattr(expense, 'rejection_comment') and expense.rejection_comment else "-",
                    'remarks': expense.remarks if expense.remarks else "No Remarks",  # Ensure remarks are passed
                    'status': 'Rejected' if expense.is_rejected else ('Approved' if expense.ticket_amount and expense.ticket_amount > 0 else 'Pending')

                }
                for expense in user_expenses
            ]

            expenses = sorted(expenses, key=lambda x: x['created_at'], reverse=True)

        return render(request, 'history.html', {'expenses': expenses})

    else:
        return render(request, 'history.html', {'expenses': None})
    
    

@login_required(login_url='login')
def save_expense(request):
    if request.method == 'POST':
        form = AdminExpenseForm(request.POST, request.FILES) if request.user.is_staff else ExpenseForm(request.POST, request.FILES)
        
        if form.is_valid():
            # Convert amount to float, safely defaulting to 0 if conversion fails
            try:
                amount = float(request.POST.get('amount', 0))
            except ValueError:
                return JsonResponse({'success': False, 'error': 'Invalid amount format'}, status=400)
            
            # Import Decimal for proper handling
            from decimal import Decimal
            decimal_amount = Decimal(str(amount))
            
            if request.user.is_staff:
                # Get the admin form data
                capital = Decimal(request.POST.get('capital', '0'))
                branch_name = request.POST.get('branch', '')
                description = request.POST.get('description', '')
                allocation_date = form.cleaned_data.get('date')
                
                # Get current fiscal year
                start_date, end_date = get_current_fiscal_year()
                
                # Check if the allocation date falls within the current fiscal year
                if not (start_date <= allocation_date <= end_date):
                    return JsonResponse({
                        'success': False,
                        'error': f'Allocation date must be within the current fiscal year ({start_date} to {end_date})'
                    }, status=400)
                
                try:
                    # Get the branch user
                    branch_user = User.objects.get(username=branch_name)
                    
                    # CHECK IF ADMIN EXPENSE ALREADY EXISTS FOR THIS BRANCH IN CURRENT FISCAL YEAR
                    existing_admin_expense = AdminExpense.objects.filter(
                        branch=branch_name,
                        date__range=[start_date, end_date]
                    ).order_by('-date').first()
                    
                    # If existing, add the new capital to the available_balance
                    if existing_admin_expense:
                        # Calculate new available balance
                        if existing_admin_expense.available_balance is None:
                            existing_admin_expense.available_balance = existing_admin_expense.capital
                            existing_admin_expense.save()
                        
                        # New available balance is existing plus new capital
                        new_available_balance = existing_admin_expense.available_balance + capital
                        
                        # Create new admin expense record with updated available balance
                        admin_expense = AdminExpense.objects.create(
                            user=request.user,
                            capital=capital,
                            branch=branch_name,
                            date=allocation_date,
                            description=description,
                            remaining_amount=capital,
                            available_balance=new_available_balance  # Set the TOTAL available balance
                        )
                    else:
                        # No existing record, create new one with capital as available balance
                        admin_expense = AdminExpense.objects.create(
                            user=request.user,
                            capital=capital,
                            branch=branch_name,
                            date=allocation_date,
                            description=description,
                            remaining_amount=capital,
                            available_balance=capital  # Initial available balance equals capital
                        )
                    
                    # Update or create FiscalYearBudget
                    try:
                        # Try to get existing fiscal year budget
                        fiscal_budget = FiscalYearBudget.objects.get(
                            user=branch_user,
                            fiscal_year_start=start_date
                        )
                        
                        # Update existing budget
                        fiscal_budget.allocated_amount += capital
                        fiscal_budget.remaining_amount = fiscal_budget.allocated_amount - fiscal_budget.utilized_amount
                        fiscal_budget.save()
                        
                    except FiscalYearBudget.DoesNotExist:
                        # Create new fiscal year budget if none exists
                        FiscalYearBudget.objects.create(
                            user=branch_user,
                            fiscal_year_start=start_date,
                            fiscal_year_end=end_date,
                            allocated_amount=capital,
                            utilized_amount=0,
                            remaining_amount=capital
                        )
                    
                    return JsonResponse({'success': True, 'message': 'Amount allocated successfully'})
                    
                except Exception as e:
                    return JsonResponse({'success': False, 'error': str(e)}, status=500)
            else:
                # Check fiscal year budget constraints for non-staff users
                start_date, end_date = get_current_fiscal_year()
                budget_check, message, remaining = check_fiscal_year_budget(request.user, decimal_amount)
                
                if not budget_check:
                    return JsonResponse({
                        'success': False,
                        'error': message,
                        'remaining_amount': str(remaining)
                    }, status=400)
                
                try:
                    # Get the latest admin expense record WITH FUNDS for this user in current fiscal year
                    admin_expense = AdminExpense.objects.filter(
                        branch=request.user.username,
                        date__range=[start_date, end_date],
                        available_balance__gt=0
                    ).order_by('-date', '-available_balance').first()
                    
                    # If no records with positive balance found, check if any records exist at all
                    if not admin_expense:
                        admin_expense = AdminExpense.objects.filter(
                            branch=request.user.username,
                            date__range=[start_date, end_date]
                        ).latest('date')
                        
                        # If available_balance is None, initialize it
                        if admin_expense.available_balance is None:
                            admin_expense.available_balance = admin_expense.capital
                            admin_expense.save()
                    
                    # Check if there's enough budget
                    if decimal_amount > admin_expense.available_balance:
                        return JsonResponse({
                            'success': False,
                            'error': f'Requested amount exceeds your available budget of ₹{admin_expense.available_balance} for fiscal year {start_date.year}-{end_date.year}',
                            'available_balance': str(admin_expense.available_balance)
                        }, status=400)
                    elif admin_expense.available_balance <= Decimal('0'):
                        return JsonResponse({
                            'success': False,
                            'error': f'Your budget is depleted for fiscal year {start_date.year}-{end_date.year}. You cannot make any more entries until additional budget is allocated.',
                            'available_balance': '0.00'
                        }, status=400)
                    
                    # Immediately deduct the amount from available_balance to prevent further entries
                    admin_expense.available_balance -= decimal_amount
                    admin_expense.save()
                    
                except AdminExpense.DoesNotExist:
                    return JsonResponse({
                        'success': False,
                        'error': f'No budget allocation found for fiscal year {start_date.year}-{end_date.year}'
                    }, status=400)
                
                # Proceed with saving the expense for non-staff users
                expense = form.save(commit=False)
                expense.user = request.user
                expense.status = 'Pending'  # Set status to pending for admin approval
                
                bill = request.FILES.get('bill')
                billdate = request.POST.get('billdate', None)
                if bill:
                    # Validate file type
                    import os
                    file_name, file_extension = os.path.splitext(bill.name)
                    if file_extension.lower() not in ['.pdf', '.jpg', '.jpeg', '.png']:
                        return JsonResponse({'success': False, 'error': 'Unsupported file type'}, status=400)
                    expense.bill = bill
                    expense.billdate = billdate
                
                expense.save()
                
                return JsonResponse({
                    'success': True,
                    'message': 'Expense details submitted successfully! Waiting for approval.',
                    'available_balance': str(admin_expense.available_balance)
                })
        else:
            # Handle form validation errors
            errors_dict = {field: form.errors.get(field)[0] for field in form.errors}
            return JsonResponse({'success': False, 'errors': errors_dict}, status=400)
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'}, status=400)



def update_fiscal_year_budget(user, expense_amount, expense_date):
    """
    Updates the fiscal year budget for a user when a new expense is added
    """
    # Determine which fiscal year this expense belongs to
    if expense_date.month < 4:
        fiscal_start = date(expense_date.year - 1, 4, 1)
        fiscal_end = date(expense_date.year, 3, 31)
    else:
        fiscal_start = date(expense_date.year, 4, 1)
        fiscal_end = date(expense_date.year + 1, 3, 31)
    
    try:
        # Get or create the fiscal year budget
        fiscal_budget, created = FiscalYearBudget.objects.get_or_create(
            user=user,
            fiscal_year_start=fiscal_start,
            defaults={
                'fiscal_year_end': fiscal_end,
                'allocated_amount': 0,
                'utilized_amount': 0,
                'remaining_amount': 0
            }
        )
        
        # Update utilized and remaining amounts
        fiscal_budget.utilized_amount += expense_amount
        fiscal_budget.remaining_amount = fiscal_budget.allocated_amount - fiscal_budget.utilized_amount
        fiscal_budget.save()
        
        return True
    except Exception as e:
        print(f"Error updating fiscal year budget: {str(e)}")
        return False
    

def get_or_update_fiscal_year_budget(user, fiscal_start, fiscal_end, allocated_amount=None):
    """
    Gets or creates a fiscal year budget record and optionally updates allocated amount
    Returns the fiscal year budget record
    """
    try:
        fiscal_budget, created = FiscalYearBudget.objects.get_or_create(
            user=user,
            fiscal_year_start=fiscal_start,
            defaults={
                'fiscal_year_end': fiscal_end,
                'allocated_amount': allocated_amount or 0,
                'utilized_amount': 0,
                'remaining_amount': allocated_amount or 0
            }
        )
        
        # If not created and allocated_amount is provided, update the allocation
        if not created and allocated_amount is not None:
            fiscal_budget.allocated_amount += allocated_amount
            fiscal_budget.remaining_amount = fiscal_budget.allocated_amount - fiscal_budget.utilized_amount
            fiscal_budget.save()
            
        return fiscal_budget
    except Exception as e:
        print(f"Error with fiscal year budget: {str(e)}")
        return None

    

@login_required(login_url='login')
def get_remaining_budget(request):
    if request.method == 'GET':
        try:
            admin_expense = AdminExpense.objects.filter(
                branch=request.user.username
            ).latest('date')
            
            # Initialize available_balance if it's None
            if admin_expense.available_balance is None:
                admin_expense.available_balance = admin_expense.capital
                admin_expense.save()
            
            # Calculate pending approval amounts (for display only)
            from decimal import Decimal
            pending_expenses = Expense.objects.filter(
                user=request.user,
                status='Pending'
            ).aggregate(total=models.Sum('amount'))
            
            pending_amount = pending_expenses['total'] or Decimal('0')
            
            return JsonResponse({
                'success': True,
                'total_allocated': float(admin_expense.capital),
                'remaining_amount': float(admin_expense.remaining_amount or 0),  # For admin approval tracking
                'available_balance': float(admin_expense.available_balance or 0),  # For new expense submissions
                'pending_amount': float(pending_amount)
            })
        except AdminExpense.DoesNotExist:
            return JsonResponse({
                'success': False,
                'error': 'No budget allocation found'
            })
    
    return JsonResponse({
        'success': False,
        'error': 'Invalid request method'
    })



def profile(request):
    return render(request, "profile.html")


@login_required(login_url='login')
def admin_entry(request):
    if request.method == 'POST':
        form = AdminExpenseForm(request.POST)
        if form.is_valid():
            # Get the entered username from the form
            username = form.cleaned_data['branch']
            new_capital = form.cleaned_data['capital']
            
            # Verify if the username exists
            user = get_object_or_404(User, username=username)
            
            # Check if there's an existing allocation for this branch
            from decimal import Decimal
            try:
                existing_expense = AdminExpense.objects.filter(
                    branch=username
                ).latest('date')
                
                # Calculate new available balance by adding to existing
                existing_balance = existing_expense.available_balance or Decimal('0')
                new_available_balance = existing_balance + new_capital
                
                # Create the new allocation record
                admin_expense = form.save(commit=False)
                admin_expense.user = request.user
                admin_expense.remaining_amount = new_capital  # Just this allocation
                admin_expense.available_balance = new_available_balance  # Total after adding
                admin_expense.save()
                
            except AdminExpense.DoesNotExist:
                # No existing allocation, create new one
                admin_expense = form.save(commit=False)
                admin_expense.user = request.user
                admin_expense.remaining_amount = new_capital
                admin_expense.available_balance = new_capital
                admin_expense.save()
         
            messages.success(request, f'Admin Expense details saved successfully for {username}!')
            return redirect('admin_history')  # Redirect to admin history page after saving
        else:
            errors_dict = {field: form.errors.get(field)[0] for field in form.errors}
            return JsonResponse({'success': False, 'errors': errors_dict}, status=400)
    else:
        form = AdminExpenseForm()
 
    return render(request, 'admin_entry.html', {'form': form})

# Fixed Django View for admin_history
@login_required(login_url='')
def admin_history(request):
    # Get current time
    current_time = datetime.now()
    
    # Calculate date 2 months ago
    two_months_ago = current_time - timedelta(days=60)  # Approximate 2 months
    
    # Get filter parameters from request
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    branch = request.GET.get('branch', 'all')
    
    # Start with base queryset - get ALL admin expenses without filtering
    admin_expenses_query = AdminExpense.objects.all().order_by('-date')
    
    # Apply filters if provided in request
    if start_date and end_date and start_date != '' and end_date != '':
        try:
            # Parse dates with error handling
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
            
            # Adjust end date to include the entire day
            end_date_obj = end_date_obj + timedelta(days=1)
            
            # Filter by date range
            admin_expenses = admin_expenses_query.filter(
                date__gte=start_date_obj,
                date__lt=end_date_obj
            )
            
            # If branch is specified and not 'all', add branch filter
            if branch and branch != 'all':
                admin_expenses = admin_expenses.filter(branch=branch)
        except ValueError:
            # Fallback to default 2 months data if date parsing fails
            admin_expenses = admin_expenses_query.filter(date__gte=two_months_ago)
    else:
        # Default: show only last 2 months data
        admin_expenses = admin_expenses_query.filter(date__gte=two_months_ago)
    
    # Get regular users for branch dropdown
    regular_users = User.objects.filter(is_staff=False)
    
    return render(request, 'admin_history.html', {
        'admin_expenses': admin_expenses,
        'regular_users': regular_users
    })


@login_required(login_url='login')
def branch_view(request):
    if not request.user.is_authenticated or not request.user.is_staff:
        return render(request, 'branch.html', {'regular_users': None, 'user_expenses': None})
    
    # Get all regular users (non-staff)
    regular_users = User.objects.filter(is_staff=False)
    
    # Determine the appropriate financial year start date (April 1st)
    today = now()
    current_year = today.year
    # If current month is January-March, use previous year's April 1st
    if today.month < 4:
        financial_year_start = datetime(current_year - 1, 4, 1)
    else:
        financial_year_start = datetime(current_year, 4, 1)
    
    # Format dates for display and comparison
    financial_year_start_str = financial_year_start.strftime('%Y-%m-%d')
    default_end = today.strftime('%Y-%m-%d')
    
    # Get filter values from request
    start_date = request.GET.get('start_date', financial_year_start_str)
    end_date = request.GET.get('end_date', default_end)
    selected_branch = request.GET.get('branch', '')
    selected_status = request.GET.get('status', '')
    
    # Ensure start_date is not before financial_year_start
    try:
        start_datetime = datetime.strptime(start_date, '%Y-%m-%d')
        if start_datetime < financial_year_start:
            start_datetime = financial_year_start
            start_date = financial_year_start_str
            # You might want to add a message here to notify the user
    except ValueError:
        # If date parsing fails, use financial year start date
        start_datetime = financial_year_start
        start_date = financial_year_start_str
    
    # Parse end date with validation
    try:
        end_datetime = datetime.strptime(end_date, '%Y-%m-%d')
        # Add 23:59:59 to end date to include the entire day
        end_datetime = end_datetime.replace(hour=23, minute=59, second=59)
    except ValueError:
        # If end date parsing fails, use current date
        end_datetime = today.replace(hour=23, minute=59, second=59)
        end_date = default_end
    
    # Base query - all expenses from non-staff users, starting from financial year start
    expenses = Expense.objects.filter(
        user__is_staff=False,
        created_at__gte=financial_year_start  # This is the key constraint
    )
    
    # Apply date filter if provided and valid
    expenses = expenses.filter(created_at__gte=start_datetime, created_at__lte=end_datetime)
    
    # Apply branch filter if a specific branch is selected
    if selected_branch and selected_branch != '0':  # '0' is the value for "Select Branch"
        expenses = expenses.filter(user__username=selected_branch)
    
    # Apply status filter
    if selected_status and selected_status != '0':  # '0' is the value for "select status"
        if selected_status == "Approved":
            expenses = expenses.exclude(ticket_amount__isnull=True).filter(ticket_amount__gt=0, is_rejected=False)
        elif selected_status == "Pending":
            # Modified to ensure both ticket_amount is 0 or null AND is_rejected is False
            from django.db.models import Q
            expenses = expenses.filter(
                Q(ticket_amount=0) | Q(ticket_amount__isnull=True),
                is_rejected=False
            )
        elif selected_status == "Rejected":
            expenses = expenses.filter(is_rejected=True)
    
    # Filter users to only include those who have matching expenses
    filtered_users = regular_users.filter(expense__in=expenses).distinct()
    
    return render(request, 'branch.html', {
        'regular_users': filtered_users,  # Only show branches with matching expenses
        'user_expenses': expenses,
        'start_date': start_date,
        'end_date': end_date,
        'selected_branch': selected_branch,
        'selected_status': selected_status,
        'financial_year_start': financial_year_start_str,  # Pass this to the template
    })



def delete_expense(request):
    if request.method == 'POST' and request.is_ajax():
        expense_id = request.POST.get('expense_id')

        try:
            expense = AdminExpense.objects.get(pk=expense_id)
            expense.delete()
            return JsonResponse({'success': True})
        except AdminExpense.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Expense not found'}, status=404)
    else:
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)


@csrf_exempt
def update_amount(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            expense_id = data['expense_id']
            ticket_amount = data['ticket_amount']

            # Update the ticket amount for the user expense
            expense = Expense.objects.get(pk=expense_id)
            expense.ticket_amount = ticket_amount
            expense.save()

            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})

    return JsonResponse({'success': False, 'error': 'Invalid request method'})

csrf_exempt
def update_remaining_amount(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            branch_username = data['branch_username']
            deducted_amount = data['deducted_amount']

            # Update the remaining amount for the branch user in the backend
            admin_expense = AdminExpense.objects.filter(branch=branch_username).first()
            if admin_expense:
                admin_expense.capital -= deducted_amount
                admin_expense.save()

                return JsonResponse({'success': True, 'remaining_amount': admin_expense.capital})
            else:
                return JsonResponse({'success': False, 'error': 'Admin expense not found'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})

    return JsonResponse({'success': False, 'error': 'Invalid request method'})

def filter_data(request):
    if request.method == 'GET':
        # Get the parameters from the request
        status = request.GET.get('status')
        branch = request.GET.get('branch')
        start_date = request.GET.get('start_date')
        end_date = request.GET.get('end_date')

        # Perform filtering based on the parameters
        queryset = Expense.objects.all()  # Replace 'YourModel' with your actual model name

        # Apply filters
        if status != '0':  # '0' indicates the default option
            queryset = queryset.filter(status=status)
        if branch != '0':
            queryset = queryset.filter(branch=branch)
        if start_date:
            queryset = queryset.filter(date__gte=start_date)
        if end_date:
            queryset = queryset.filter(date__lte=end_date)

        # Serialize queryset to JSON
        data = list(queryset.values())  # Convert queryset to list of dictionaries

        # Return filtered data as JSON response
        return JsonResponse(data, safe=False)
    
def get_branch_name(request):
    # Fetch usernames from the database
    regular_users = User.objects.filter(is_staff=False)

    return render(request, 'branch.html', {'regular_users': regular_users,})

def updateRemAmount(branch_summary):
    for branch_info in branch_summary:
        branch_username = branch_info['branch_username']
        remaining_amount = branch_info['remaining_amount']

        try:
            # Update AdminExpense table with remaining_amount
            admin_expense_obj = AdminExpense.objects.filter(branch=branch_username).latest('date')
            admin_expense_obj.remaining_amount = remaining_amount
            admin_expense_obj.save()
        except ObjectDoesNotExist:
            # Handle the case when no AdminExpense object is found for the branch
            print(f"No AdminExpense found for branch {branch_username}")



@csrf_exempt 
def reject_expense(request):     
    if request.method == 'POST':         
        try:             
            data = json.loads(request.body)             
            expense_id = data['expense_id']             
            rejection_comment = data.get('rejection_comment', '')  # Get the comment from request                          
            
            # Retrieve the expense to be rejected             
            expense = Expense.objects.get(pk=expense_id)
            
            # **NEW CODE - CHECK IF ALREADY REJECTED TO PREVENT DOUBLE RESTORATION**
            if expense.is_rejected:
                return JsonResponse({
                    'success': False, 
                    'error': 'This expense has already been rejected'
                })
            # **END OF CHECK**
            
            # **NEW CODE - RESTORE BALANCE WHEN REJECTING**
            # Get the user who made the expense
            expense_user = expense.user
            
            # Get the latest AdminExpense record for this user (branch)
            try:
                latest_admin_expense = AdminExpense.objects.filter(
                    branch=expense_user.username
                ).latest('date')
                
                # Add back the expense amount to the available balance
                latest_admin_expense.available_balance += expense.amount
                latest_admin_expense.save()
                
            except AdminExpense.DoesNotExist:
                # If no AdminExpense record exists, create one with the restored amount
                # This shouldn't normally happen, but it's a safety measure
                AdminExpense.objects.create(
                    user=request.user,  # The admin who is rejecting
                    branch=expense_user.username,
                    capital=expense.amount,
                    remaining_amount=expense.amount,
                    available_balance=expense.amount,
                    date=timezone.now()
                )
            # **END OF NEW CODE**
                            
            # Mark the expense as rejected and save the comment             
            expense.is_rejected = True  # Fixed: was Trueno             
            expense.rejection_comment = rejection_comment  # Save the comment to db             
            expense.save()  # This saves to the database                          
            
            return JsonResponse({
                'success': True,
                'message': f'Expense rejected and ₹{expense.amount} restored to user balance'
            })
            
        except Expense.DoesNotExist:             
            return JsonResponse({'success': False, 'error': 'Expense does not exist'})         
        except Exception as e:             
            return JsonResponse({'success': False, 'error': str(e)})          
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})


def save_bank_account(request):
    if request.method == 'POST':
        # Extract data from POST request
        emp_code = request.POST.get('empCode')
        mobile_number = request.POST.get('mobileNumber')
        account_number = request.POST.get('accountNumber')
        ifsc_code = request.POST.get('ifcCode')
        bank_name = request.POST.get('bankName')
        bank_branch = request.POST.get('bankBranch')
        added_date = datetime.now()  # ✅ Corrected datetime usage
        added_person_name = request.POST.get('addedPersonName')
        branch_name = request.user.username
        branch_code = request.user.first_name

        # Create and save BankAccount object
        bank_account = BankAccount(
            emp_code=emp_code,
            mobile_number=mobile_number,
            account_number=account_number,
            ifsc_code=ifsc_code,
            bank_name=bank_name,
            bank_branch=bank_branch,
            added_date=added_date,
            added_person_name=added_person_name,
            branch_name=branch_name,
            branch_code=branch_code
        )
        bank_account.save()

        return JsonResponse({'message': 'Bank account details saved successfully.'})
    else:
        return JsonResponse({'error': 'Invalid request method.'}, status=400)

def bank_account_details(request):
    if request.user.is_staff:
        bank_accounts = BankAccount.objects.all()
        data = {
            'bank_accounts': list(bank_accounts.values())
        }
        return JsonResponse(data)
    else:
        return JsonResponse({'error': 'You are not authorized to view this page.'})
    
def list_expenses(request):
    if request.user.is_staff:
        # Get filter parameters from request
        branch = request.GET.get('branch')
        start_date_str = request.GET.get('start_date')
        end_date_str = request.GET.get('end_date')
        
        # Start with base query - expenses with approved amounts
        query = Expense.objects.filter(~Q(ticket_amount=None))
        
        # Apply date filters if provided
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
                query = query.filter(created_at__gte=start_date)
            except ValueError:
                # If invalid date format, use default (2 months ago)
                start_date = datetime.now() - timedelta(days=60)
                query = query.filter(created_at__gte=start_date)
        else:
            # Default filter - last 2 months
            start_date = datetime.now() - timedelta(days=60)
            query = query.filter(created_at__gte=start_date)
        
        if end_date_str:
            try:
                # Add 1 day to include the end date fully
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d') + timedelta(days=1)
                query = query.filter(created_at__lt=end_date)
            except ValueError:
                pass
        
        # Apply branch filter if provided
        if branch and branch != 'all':
            # Get the user ID for the branch
            branch_user = User.objects.filter(username=branch).first()
            if branch_user:
                query = query.filter(user_id=branch_user.id)
        
        # Order by most recent first
        expenses = query.values().order_by('-created_at')
        
        # Replace user_id with username
        for expense in expenses:
            user_id = expense['user_id']
            user = User.objects.filter(id=user_id).first()
            if user:
                expense['user'] = user.username
        
        data = {'expenses': list(expenses)}
        return JsonResponse(data)
    else:
        return JsonResponse({'error': 'You are not authorized to view this page.'})
    

def generate_daily_balance_for_branch(branch_username, statement_date=None):
    """
    Generates daily balance record for a specific branch.
    Called at EOD (End of Day) or manually.
    
    Logic:
    - Opening Balance = Previous day's closing balance
    - Debit = New allocations from head office on this date
    - Credit = Approved expenses on this date
    - Closing = Opening + Debit - Credit
    """
    if statement_date is None:
        statement_date = date.today()
    
    try:
        branch_user = User.objects.get(username=branch_username)
    except User.DoesNotExist:
        branch_user = None
    
    # Get previous day's closing balance (or 0 if no previous record)
    previous_balance = DailyBranchBalance.objects.filter(
        branch=branch_username,
        statement_date__lt=statement_date
    ).order_by('-statement_date').first()
    
    opening_balance = previous_balance.closing_balance if previous_balance else Decimal('0')
    
    # Calculate DEBIT (New allocations from head office on this date)
    debit_amount = AdminExpense.objects.filter(
        branch=branch_username,
        date=statement_date
    ).aggregate(total=Sum('capital'))['total'] or Decimal('0')
    
    # Calculate CREDIT (Approved expenses on this date)
    credit_amount = Expense.objects.filter(
        user__username=branch_username,
        created_at__date=statement_date,
        ticket_amount__gt=0,
        is_rejected=False
    ).aggregate(total=Sum('ticket_amount'))['total'] or Decimal('0')
    
    # Calculate closing balance
    closing_balance = opening_balance + debit_amount - credit_amount
    
    # Create or update the daily balance record
    daily_balance, created = DailyBranchBalance.objects.update_or_create(
        branch=branch_username,
        statement_date=statement_date,
        defaults={
            'branch_user': branch_user,
            'opening_balance': opening_balance,
            'debit_amount': debit_amount,
            'credit_amount': credit_amount,
            'closing_balance': closing_balance,
        }
    )
    
    return daily_balance, created


def generate_daily_balances_for_all_branches(statement_date=None):
    """
    Generates daily balance records for ALL branches on a specific date.
    Should be called at EOD for all branches.
    """
    if statement_date is None:
        statement_date = date.today()
    
    all_branches = User.objects.filter(is_staff=False).values_list('username', flat=True)
    
    results = []
    for branch_username in all_branches:
        daily_balance, created = generate_daily_balance_for_branch(branch_username, statement_date)
        results.append({
            'branch': branch_username,
            'created': created,
            'daily_balance': daily_balance
        })
    
    return results


def generate_eod_balances(request):
    """
    Admin endpoint to manually trigger EOD balance generation for today.
    Can be called via cron job or manually by admin.
    """
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'Unauthorized'}, status=403)
    
    try:
        results = generate_daily_balances_for_all_branches(date.today())
        
        return JsonResponse({
            'success': True,
            'message': f'EOD balances generated for {len(results)} branches',
            'results': results
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ============================================================================
# DAILY ACCOUNT STATEMENT REPORT GENERATION
# ============================================================================

@login_required(login_url='login')
def generate_account_statement_report(request):
    """
    Generates account statement report for a branch.
    Can be called for a date range.
    Returns JSON with statement data.
    """
    if request.method == 'GET':
        branch = request.GET.get('branch')
        from_date_str = request.GET.get('from_date')
        to_date_str = request.GET.get('to_date')
        
        # Validate parameters
        if not branch:
            return JsonResponse({'success': False, 'error': 'Branch is required'}, status=400)
        
        try:
            from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date() if from_date_str else date.today() - timedelta(days=30)
            to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date() if to_date_str else date.today()
        except ValueError:
            return JsonResponse({'success': False, 'error': 'Invalid date format'}, status=400)
        
        # Get daily balances for the date range
        daily_balances = DailyBranchBalance.objects.filter(
            branch=branch,
            statement_date__gte=from_date,
            statement_date__lte=to_date
        ).order_by('statement_date')
        
        if not daily_balances.exists():
            return JsonResponse({
                'success': False,
                'error': f'No data found for branch {branch} in the given date range'
            }, status=404)
        
        # Prepare report data
        report_data = []
        for balance in daily_balances:
            report_data.append({
                'date': balance.statement_date.strftime('%Y-%m-%d'),
                'opening_balance': float(balance.opening_balance),
                'debit_amount': float(balance.debit_amount),
                'credit_amount': float(balance.credit_amount),
                'closing_balance': float(balance.closing_balance),
            })
        
        # Calculate totals
        total_opening = daily_balances.first().opening_balance
        total_debit = daily_balances.aggregate(Sum('debit_amount'))['debit_amount__sum'] or Decimal('0')
        total_credit = daily_balances.aggregate(Sum('credit_amount'))['credit_amount__sum'] or Decimal('0')
        total_closing = daily_balances.last().closing_balance
        
        return JsonResponse({
            'success': True,
            'branch': branch,
            'from_date': from_date.strftime('%Y-%m-%d'),
            'to_date': to_date.strftime('%Y-%m-%d'),
            'statement': report_data,
            'summary': {
                'total_opening_balance': float(total_opening),
                'total_debit_amount': float(total_debit),
                'total_credit_amount': float(total_credit),
                'total_closing_balance': float(total_closing),
            }
        })


@login_required(login_url='login')
def download_account_statement_excel(request):
    """
    Downloads account statement as Excel file.
    Supports downloading all branches in a single file.
    """
    if request.method == 'GET':
        branch = request.GET.get('branch')
        from_date_str = request.GET.get('from_date')
        to_date_str = request.GET.get('to_date')
        
        if not branch:
            return JsonResponse({'success': False, 'error': 'Branch is required'}, status=400)
        
        try:
            from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date() if from_date_str else date.today() - timedelta(days=30)
            to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date() if to_date_str else date.today()
        except ValueError:
            return JsonResponse({'success': False, 'error': 'Invalid date format'}, status=400)
        
        # Create Excel workbook
        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Account Statement"
        
        # Define styles (same as before)
        header_fill = PatternFill(start_color="5D001E", end_color="5D001E", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=12)
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        currency_format = '#,##0.00'
        center_alignment = Alignment(horizontal='center', vertical='center')
        
        # Get branches to process
        if branch == 'all':
            branches = User.objects.filter(is_staff=False).values_list('username', flat=True).order_by('username')
            title_text = "Daily Account Statement - All Branches"
        else:
            branches = [branch]
            title_text = f"Daily Account Statement - {branch}"
        
        # Add title
        worksheet.merge_cells('A1:E1')
        title_cell = worksheet['A1']
        title_cell.value = title_text
        title_cell.font = Font(bold=True, size=14, color="5D001E")
        title_cell.alignment = center_alignment
        
        # Add date range info
        worksheet.merge_cells('A2:E2')
        date_range_cell = worksheet['A2']
        date_range_cell.value = f"Period: {from_date.strftime('%d-%m-%Y')} to {to_date.strftime('%d-%m-%Y')}"
        date_range_cell.font = Font(italic=True, size=10)
        date_range_cell.alignment = center_alignment
        
        # Add headers
        headers = ['Date', 'Opening Balance', 'Debit Amount', 'Credit Amount', 'Closing Balance']
        for col_num, header in enumerate(headers, 1):
            cell = worksheet.cell(row=4, column=col_num)
            cell.value = header
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border
            cell.alignment = center_alignment
        
        row_num = 5
        grand_total_opening = Decimal('0')
        grand_total_debit = Decimal('0')
        grand_total_credit = Decimal('0')
        grand_total_closing = Decimal('0')
        
        # Process each branch
        for branch_name in branches:
            daily_balances = DailyBranchBalance.objects.filter(
                branch=branch_name,
                statement_date__gte=from_date,
                statement_date__lte=to_date
            ).order_by('statement_date')
            
            if not daily_balances.exists():
                continue
            
            # Add branch header (if multiple branches)
            if len(branches) > 1:
                worksheet.merge_cells(f'A{row_num}:E{row_num}')
                branch_header = worksheet.cell(row=row_num, column=1)
                branch_header.value = f"Branch: {branch_name}"
                branch_header.font = Font(bold=True, size=11, color="5D001E")
                branch_header.fill = PatternFill(start_color="E8E8E8", end_color="E8E8E8", fill_type="solid")
                branch_header.alignment = center_alignment
                for col in range(1, 6):
                    worksheet.cell(row=row_num, column=col).border = border
                row_num += 1
            
            # Add data rows for this branch
            for balance in daily_balances:
                worksheet.cell(row=row_num, column=1).value = balance.statement_date.strftime('%d-%m-%Y')
                worksheet.cell(row=row_num, column=2).value = float(balance.opening_balance)
                worksheet.cell(row=row_num, column=3).value = float(balance.debit_amount)
                worksheet.cell(row=row_num, column=4).value = float(balance.credit_amount)
                worksheet.cell(row=row_num, column=5).value = float(balance.closing_balance)
                
                # Format cells
                for col in range(1, 6):
                    cell = worksheet.cell(row=row_num, column=col)
                    cell.border = border
                    if col > 1:
                        cell.number_format = currency_format
                        cell.alignment = Alignment(horizontal='right')
                    else:
                        cell.alignment = center_alignment
                
                row_num += 1
            
            # Add branch subtotal
            branch_total_opening = daily_balances.first().opening_balance
            branch_total_debit = daily_balances.aggregate(Sum('debit_amount'))['debit_amount__sum'] or Decimal('0')
            branch_total_credit = daily_balances.aggregate(Sum('credit_amount'))['credit_amount__sum'] or Decimal('0')
            branch_total_closing = daily_balances.last().closing_balance
            
            # Update grand totals
            grand_total_opening += branch_total_opening
            grand_total_debit += branch_total_debit
            grand_total_credit += branch_total_credit
            grand_total_closing = branch_total_closing  # Use last branch's closing for all branches
            
            # Add branch subtotal row
            subtotal_label = f"Subtotal - {branch_name}" if len(branches) > 1 else "TOTAL"
            worksheet.cell(row=row_num, column=1).value = subtotal_label
            worksheet.cell(row=row_num, column=2).value = float(branch_total_opening)
            worksheet.cell(row=row_num, column=3).value = float(branch_total_debit)
            worksheet.cell(row=row_num, column=4).value = float(branch_total_credit)
            worksheet.cell(row=row_num, column=5).value = float(branch_total_closing)
            
            # Format subtotal row
            for col in range(1, 6):
                cell = worksheet.cell(row=row_num, column=col)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")
                cell.border = border
                if col > 1:
                    cell.number_format = currency_format
                    cell.alignment = Alignment(horizontal='right')
                else:
                    cell.alignment = center_alignment
            
            row_num += 2  # Add spacing between branches
        
        # Add grand total if multiple branches
        if len(branches) > 1:
            worksheet.cell(row=row_num, column=1).value = "GRAND TOTAL"
            worksheet.cell(row=row_num, column=2).value = float(grand_total_opening)
            worksheet.cell(row=row_num, column=3).value = float(grand_total_debit)
            worksheet.cell(row=row_num, column=4).value = float(grand_total_credit)
            worksheet.cell(row=row_num, column=5).value = float(grand_total_closing)
            
            # Format grand total row
            for col in range(1, 6):
                cell = worksheet.cell(row=row_num, column=col)
                cell.font = Font(bold=True, size=11)
                cell.fill = PatternFill(start_color="5D001E", end_color="5D001E", fill_type="solid")
                cell.font = Font(bold=True, color="FFFFFF", size=11)
                cell.border = border
                if col > 1:
                    cell.number_format = currency_format
                    cell.alignment = Alignment(horizontal='right')
                else:
                    cell.alignment = center_alignment
        
        # Adjust column widths
        worksheet.column_dimensions['A'].width = 15
        worksheet.column_dimensions['B'].width = 18
        worksheet.column_dimensions['C'].width = 18
        worksheet.column_dimensions['D'].width = 18
        worksheet.column_dimensions['E'].width = 18
        
        # Create response
        filename_branch = "AllBranches" if branch == 'all' else branch
        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="AccountStatement_{filename_branch}_{date.today().strftime("%Y%m%d")}.xlsx"'
        
        workbook.save(response)
        return response
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'}, status=400)


# In views.py (temporary for testing)
def check_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        client_ip = x_forwarded_for.split(',')[0].strip()
    else:
        client_ip = request.META.get('REMOTE_ADDR')
    return HttpResponse(f"Your IP: {client_ip}")


# ============================================================================
# VIEW FOR DISPLAYING STATEMENT IN DASHBOARD
# ============================================================================

@login_required(login_url='login')
def view_account_statement(request):
    """
    Displays account statement in a formatted view.
    Can be accessed from dashboard.
    """
    branch = request.GET.get('branch', request.user.username if not request.user.is_staff else None)
    from_date_str = request.GET.get('from_date')
    to_date_str = request.GET.get('to_date')
    
    if not branch:
        return render(request, 'account_statement.html', {
            'error': 'No branch selected',
            'branches': User.objects.filter(is_staff=False)
        })
    
    try:
        from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date() if from_date_str else date.today() - timedelta(days=30)
        to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date() if to_date_str else date.today()
    except ValueError:
        from_date = date.today() - timedelta(days=30)
        to_date = date.today()
    
    daily_balances = DailyBranchBalance.objects.filter(
        branch=branch,
        statement_date__gte=from_date,
        statement_date__lte=to_date
    ).order_by('statement_date')
    
    context = {
        'branch': branch,
        'from_date': from_date.strftime('%Y-%m-%d'),
        'to_date': to_date.strftime('%Y-%m-%d'),
        'daily_balances': daily_balances,
        'branches': User.objects.filter(is_staff=False),
        'has_data': daily_balances.exists(),
    }
    
    if daily_balances.exists():
        context['summary'] = {
            'total_opening': daily_balances.first().opening_balance,
            'total_debit': daily_balances.aggregate(Sum('debit_amount'))['debit_amount__sum'] or Decimal('0'),
            'total_credit': daily_balances.aggregate(Sum('credit_amount'))['credit_amount__sum'] or Decimal('0'),
            'total_closing': daily_balances.last().closing_balance,
        }
    
    return render(request, 'account_statement.html', context)





    