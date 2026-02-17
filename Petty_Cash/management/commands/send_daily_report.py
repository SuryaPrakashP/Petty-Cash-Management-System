from django.core.management.base import BaseCommand
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.contrib.auth.models import User
from Petty_Cash.models import DailyBranchBalance, EmailConfiguration, Expense, AdminExpense
from datetime import date, timedelta, datetime
from decimal import Decimal
from django.db.models import Sum, Count, Q
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import logging
import tempfile
import os

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Send daily financial report email to configured recipients'

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Date for report (YYYY-MM-DD). Defaults to yesterday.',
        )
        parser.add_argument(
            '--test',
            action='store_true',
            help='Send test email without checking configuration',
        )

    def create_excel_report(self, branch_data, report_date, totals):
        """Create Excel file with the daily report"""
        wb = Workbook()
        ws = wb.active
        ws.title = "Daily Report"
        
        # Header styles
        header_font = Font(bold=True, color="FFFFFF", size=11)
        header_fill = PatternFill(start_color="5D001E", end_color="5D001E", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        
        # Title
        ws['A1'] = f"Daily Financial Report - {report_date.strftime('%d %B %Y')}"
        ws['A1'].font = Font(bold=True, size=14, color="5D001E")
        ws.merge_cells('A1:H1')
        ws['A1'].alignment = Alignment(horizontal="center")
        ws.row_dimensions[1].height = 25
        
        # Add info note
        ws['A2'] = "📌 New Allocation = Given yesterday | Approved = Approved yesterday | Pending = Pending yesterday | Not Approved Count = All time pending count | Current Balance = Available now"
        ws['A2'].font = Font(size=9, italic=True, color="856404")
        ws.merge_cells('A2:H2')
        ws['A2'].alignment = Alignment(horizontal="center")
        ws.row_dimensions[2].height = 35
        
        # Headers (row 3)
        headers = [
            'Branch Name',
            'New Allocation\n(Yesterday)',
            'Approved Amount\n(Yesterday)',
            'Pending Amount\n(Yesterday)',
            'Not Approved Count\n(All Time)',
            'Entries Made\n(Yesterday)',
            'Current Balance\n(Available Now)',
            'Status'
        ]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=3, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        ws.row_dimensions[3].height = 35
        
        # Data rows
        row = 4
        for branch in branch_data:
            ws.cell(row=row, column=1, value=branch['name'])
            ws.cell(row=row, column=2, value=float(branch['debit_amount']))
            ws.cell(row=row, column=3, value=float(branch['credit_amount']))
            ws.cell(row=row, column=4, value=float(branch['pending_amount']))
            ws.cell(row=row, column=5, value=branch['all_time_not_approved_count'])
            ws.cell(row=row, column=6, value=branch['entry_count'])
            ws.cell(row=row, column=7, value=float(branch['closing_balance']))
            ws.cell(row=row, column=8, value='Active' if branch['status'] == 'active' else 'Inactive')
            
            # Format currency columns
            for col in [2, 3, 4, 7]:
                ws.cell(row=row, column=col).number_format = '₹#,##0.00'
                ws.cell(row=row, column=col).alignment = Alignment(horizontal='right')
            
            # Center align count columns and status
            for col in [5, 6, 8]:
                ws.cell(row=row, column=col).alignment = Alignment(horizontal='center')
            
            # Add borders
            for col in range(1, 9):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
            
            row += 1
        
        # Totals row
        total_row = row
        ws.cell(row=total_row, column=1, value='TOTAL').font = Font(bold=True, size=12)
        ws.cell(row=total_row, column=2, value=float(totals['total_debit'])).number_format = '₹#,##0.00'
        ws.cell(row=total_row, column=2).font = Font(bold=True)
        ws.cell(row=total_row, column=2).alignment = Alignment(horizontal='right')
        
        ws.cell(row=total_row, column=3, value=float(totals['total_credit'])).number_format = '₹#,##0.00'
        ws.cell(row=total_row, column=3).font = Font(bold=True)
        ws.cell(row=total_row, column=3).alignment = Alignment(horizontal='right')
        
        ws.cell(row=total_row, column=4, value=float(totals['total_pending'])).number_format = '₹#,##0.00'
        ws.cell(row=total_row, column=4).font = Font(bold=True)
        ws.cell(row=total_row, column=4).alignment = Alignment(horizontal='right')
        
        ws.cell(row=total_row, column=5, value=totals['total_not_approved_count']).font = Font(bold=True)
        ws.cell(row=total_row, column=5).alignment = Alignment(horizontal='center')
        
        ws.cell(row=total_row, column=6, value=totals['total_entries']).font = Font(bold=True)
        ws.cell(row=total_row, column=6).alignment = Alignment(horizontal='center')
        
        ws.cell(row=total_row, column=7, value=float(totals['total_closing'])).number_format = '₹#,##0.00'
        ws.cell(row=total_row, column=7).font = Font(bold=True)
        ws.cell(row=total_row, column=7).alignment = Alignment(horizontal='right')
        
        # Add fill and borders to total row
        for col in range(1, 9):
            ws.cell(row=total_row, column=col).fill = PatternFill(start_color="FFE699", end_color="FFE699", fill_type="solid")
            ws.cell(row=total_row, column=col).border = Border(
                left=Side(style='medium'),
                right=Side(style='medium'),
                top=Side(style='medium'),
                bottom=Side(style='medium')
            )
        
        # Auto-adjust column widths
        column_widths = {
            'A': 25,  # Branch Name
            'B': 20,  # New Allocation
            'C': 20,  # Approved Amount
            'D': 20,  # Pending Amount
            'E': 20,  # Not Approved Count
            'F': 18,  # Entries Made
            'G': 22,  # Current Balance
            'H': 12   # Status
        }
        for col, width in column_widths.items():
            ws.column_dimensions[col].width = width
        
        return wb

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('\n' + '='*60))
        self.stdout.write(self.style.SUCCESS('SENDING DAILY FINANCIAL REPORT'))
        self.stdout.write(self.style.SUCCESS('='*60 + '\n'))

        try:
            # Get email configuration
            config = EmailConfiguration.objects.filter(is_active=True).first()
            
            if not config and not options['test']:
                self.stdout.write(self.style.ERROR('❌ No active email configuration found!'))
                return
            
            # Determine report date (yesterday by default)
            if options.get('date'):
                report_date = date.fromisoformat(options['date'])
            else:
                report_date = date.today() - timedelta(days=1)
            
            self.stdout.write(f'📅 Report Date: {report_date}')
            
            # Get all branches (non-staff users)
            branches = User.objects.filter(is_staff=False).order_by('username')
            
            if not branches.exists():
                self.stdout.write(self.style.ERROR('❌ No branches found!'))
                return
            
            # Collect branch data
            branch_data = []
            total_opening = Decimal('0')
            total_closing = Decimal('0')
            total_debit = Decimal('0')
            total_credit = Decimal('0')
            total_pending = Decimal('0')
            total_entries = 0
            total_balance = Decimal('0')
            total_activity = Decimal('0')
            total_not_approved_count = 0
            
            # Define yesterday's date range
            start_datetime = timezone.make_aware(
                datetime.combine(report_date, datetime.min.time())
            )
            end_datetime = timezone.make_aware(
                datetime.combine(report_date, datetime.max.time())
            )
            
            self.stdout.write(f'📊 Date Range: {start_datetime} to {end_datetime}')
            
            for branch in branches:
                # Get yesterday's daily balance for debit/credit tracking
                try:
                    daily_balance = DailyBranchBalance.objects.get(
                        branch=branch.username,
                        statement_date=report_date
                    )
                    
                    opening_balance = daily_balance.opening_balance
                    debit_amount = daily_balance.debit_amount
                    credit_amount = daily_balance.credit_amount
                    
                except DailyBranchBalance.DoesNotExist:
                    opening_balance = Decimal('0')
                    debit_amount = Decimal('0')
                    credit_amount = Decimal('0')
                
                # Get CURRENT BALANCE from AdminExpense (real-time balance)
                try:
                    admin_expenses = AdminExpense.objects.filter(
                        branch=branch.username
                    ).order_by('-date', '-id')
                    
                    if admin_expenses.exists():
                        latest_admin_expense = admin_expenses.first()
                        
                        if latest_admin_expense.available_balance is not None:
                            closing_balance = latest_admin_expense.available_balance
                        elif latest_admin_expense.remaining_amount is not None:
                            closing_balance = latest_admin_expense.remaining_amount
                        else:
                            closing_balance = Decimal('0')
                    else:
                        closing_balance = Decimal('0')
                        
                except Exception as e:
                    closing_balance = Decimal('0')
                
                # Count ONLY entries created YESTERDAY
                entry_count = Expense.objects.filter(
                    user=branch,
                    created_at__gte=start_datetime,
                    created_at__lte=end_datetime
                ).count()
                
                # Calculate YESTERDAY'S PENDING amount
                pending_expenses_yesterday = Expense.objects.filter(
                    user=branch,
                    status='Pending',
                    is_rejected=False,
                    created_at__gte=start_datetime,
                    created_at__lte=end_datetime
                ).filter(
                    Q(ticket_amount__isnull=True) | Q(ticket_amount=0)
                )
                
                pending_amount = pending_expenses_yesterday.aggregate(
                    total=Sum('amount')
                )['total'] or Decimal('0')
                
                # Count ALL TIME not approved (pending) items
                all_time_not_approved_count = Expense.objects.filter(
                    user=branch,
                    status='Pending',
                    is_rejected=False
                ).filter(
                    Q(ticket_amount__isnull=True) | Q(ticket_amount=0)
                ).count()
                
                # Calculate remaining balance
                remaining_balance = closing_balance
                
                # Calculate total activity for this branch (for chart)
                branch_total_activity = credit_amount + pending_amount
                
                # Determine status - active if had activity YESTERDAY or has PENDING items
                if credit_amount > 0 or entry_count > 0 or pending_amount > 0:
                    status = 'active'
                else:
                    status = 'inactive'
                
                branch_data.append({
                    'name': branch.username,
                    'opening_balance': opening_balance,
                    'debit_amount': debit_amount,
                    'credit_amount': credit_amount,  # Approved yesterday
                    'pending_amount': pending_amount,  # Pending yesterday
                    'all_time_not_approved_count': all_time_not_approved_count,  # All time pending count
                    'closing_balance': closing_balance,
                    'entry_count': entry_count,  # Yesterday's entries
                    'remaining_balance': remaining_balance,
                    'status': status,
                    'total_activity': branch_total_activity
                })
                
                # Update totals
                total_opening += opening_balance
                total_debit += debit_amount
                total_credit += credit_amount
                total_pending += pending_amount
                total_closing += closing_balance
                total_entries += entry_count
                total_balance += remaining_balance
                total_activity += branch_total_activity
                total_not_approved_count += all_time_not_approved_count
            
            # Sort by activity (approved + pending)
            branch_data.sort(
                key=lambda x: float(x['total_activity']), 
                reverse=True
            )
            
            # Create Excel file
            temp_dir = tempfile.gettempdir()
            excel_filename = os.path.join(temp_dir, f'daily_report_{report_date.strftime("%Y%m%d")}.xlsx')
            
            wb = self.create_excel_report(
                branch_data, 
                report_date,
                {
                    'total_opening': total_opening,
                    'total_debit': total_debit,
                    'total_credit': total_credit,
                    'total_pending': total_pending,
                    'total_not_approved_count': total_not_approved_count,
                    'total_closing': total_closing,
                    'total_entries': total_entries
                }
            )
            wb.save(excel_filename)
            self.stdout.write(self.style.SUCCESS(f'✅ Excel file created: {excel_filename}'))
            
            # Prepare context for email template
            context = {
                'report_date': report_date,
                'branch_data': branch_data,
                'total_opening': total_opening,
                'total_debit': total_debit,
                'total_credit': total_credit,
                'total_pending': total_pending,
                'total_not_approved_count': total_not_approved_count,
                'total_closing': total_closing,
                'total_entries': total_entries,
                'total_balance': total_balance,
                'total_activity': total_activity,
                'total_branches': len(branch_data),
                'active_branches': len([b for b in branch_data if b['status'] == 'active']),
                'top_branches': branch_data[:5],
            }
            
            # Render email template
            html_content = render_to_string('emails/daily_report.html', context)
            text_content = strip_tags(html_content)
            
            # Prepare email
            subject = f'Daily Financial Report - {report_date.strftime("%d %B %Y")}'
            
            if options['test']:
                recipients = ['test@example.com']
                from_email = 'noreply@company.com'
            else:
                recipients = config.get_recipient_list()
                from_email = config.email_host_user
            
            self.stdout.write(f'📧 Sending to: {", ".join(recipients)}')
            
            # Create email
            email = EmailMultiAlternatives(
                subject=subject,
                body=text_content,
                from_email=from_email,
                to=recipients
            )
            email.attach_alternative(html_content, "text/html")
            
            # Attach Excel file
            with open(excel_filename, 'rb') as f:
                email.attach(
                    f'Daily_Report_{report_date.strftime("%Y%m%d")}.xlsx',
                    f.read(),
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                )
            
            # Send email
            if not options['test']:
                from django.conf import settings
                settings.EMAIL_HOST = config.email_host 
                settings.EMAIL_PORT = config.email_port
                settings.EMAIL_USE_TLS = config.email_use_tls 
                settings.EMAIL_HOST_USER = config.email_host_user
                settings.EMAIL_HOST_PASSWORD = config.email_host_password
            
            email.send()
            
            # Clean up temp file
            try:
                os.remove(excel_filename)
                self.stdout.write(f'🗑️ Cleaned up temporary file: {excel_filename}')
            except Exception as e:
                self.stdout.write(self.style.WARNING(f'⚠️ Could not delete temp file: {e}'))
            
            self.stdout.write(self.style.SUCCESS(f'\n✅ Email sent successfully!'))
            self.stdout.write(self.style.SUCCESS(f'📊 Report Summary:'))
            self.stdout.write(f'   - Total Branches: {len(branch_data)}')
            self.stdout.write(f'   - Active Branches: {len([b for b in branch_data if b["status"] == "active"])}')
            self.stdout.write(f'   - Total Entries (Yesterday): {total_entries}')
            self.stdout.write(f'   - Total New Allocations (Yesterday): ₹{total_debit:,.2f}')
            self.stdout.write(f'   - Total Approved (Yesterday): ₹{total_credit:,.2f}')
            self.stdout.write(f'   - Total Pending (Yesterday): ₹{total_pending:,.2f}')
            self.stdout.write(f'   - Total Not Approved Count (All Time): {total_not_approved_count}')
            self.stdout.write(f'   - Total Available Balance: ₹{total_balance:,.2f}')
            self.stdout.write(self.style.SUCCESS('='*60 + '\n'))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'\n❌ Error: {str(e)}'))
            logger.error(f'Daily report error: {str(e)}', exc_info=True) 
            raise 

        