from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from Petty_Cash.models import AdminExpense, Expense, DailyBranchBalance, BranchAccountStatement
from django.db.models import Sum, Q
from django.utils import timezone
from datetime import date, datetime, timedelta
from decimal import Decimal

class Command(BaseCommand):
    help = 'Generate daily balance data for a specific branch or all branches'

    def add_arguments(self, parser):
        parser.add_argument(
            'branch',
            nargs='?',
            type=str,
            help='Branch name (e.g., "Chengalpattu"). Leave empty to process all branches.'
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('\n' + '='*60))
        self.stdout.write(self.style.SUCCESS('GENERATING DAILY BALANCES (TIMEZONE-SAFE)'))
        self.stdout.write(self.style.SUCCESS('='*60 + '\n'))

        try:
            branch_filter = options.get('branch')
            
            # Get branches based on filter
            if branch_filter:
                branches = list(AdminExpense.objects.filter(
                    branch__icontains=branch_filter
                ).values_list('branch', flat=True).distinct())
                
                if not branches:
                    self.stdout.write(self.style.ERROR(f"❌ No branch found with name: '{branch_filter}'"))
                    self.stdout.write(self.style.WARNING('\nAvailable branches:'))
                    all_branches = AdminExpense.objects.values_list('branch', flat=True).distinct()
                    for b in sorted(all_branches):
                        self.stdout.write(f'  - {b}')
                    return
                
                self.stdout.write(self.style.SUCCESS(f'🔍 Searching for branch: "{branch_filter}"'))
            else:
                branches = list(AdminExpense.objects.values_list('branch', flat=True).distinct())
                self.stdout.write(self.style.SUCCESS('📊 Processing ALL branches'))
            
            if not branches:
                self.stdout.write(self.style.ERROR('❌ No branches found!'))
                return

            # ============================================================
            # BUILD BRANCH → USER_ID MAPPING
            # ============================================================
            self.stdout.write(self.style.SUCCESS('\n🔗 Building Branch → User ID Mapping...'))
            branch_to_user_id = {}
            
            for branch_name in branches:
                try:
                    user = User.objects.get(username__iexact=branch_name)
                    branch_to_user_id[branch_name] = user.id
                    self.stdout.write(f'   ✅ {branch_name} → User ID: {user.id}')
                except User.DoesNotExist:
                    try:
                        user = User.objects.get(first_name__iexact=branch_name)
                        branch_to_user_id[branch_name] = user.id
                        self.stdout.write(f'   ✅ {branch_name} → User ID: {user.id} (via first_name)')
                    except User.DoesNotExist:
                        self.stdout.write(self.style.WARNING(f'   ⚠️  {branch_name} → No matching user'))
                        branch_to_user_id[branch_name] = None
                except User.MultipleObjectsReturned:
                    user = User.objects.filter(username__iexact=branch_name).first()
                    branch_to_user_id[branch_name] = user.id
                    self.stdout.write(self.style.WARNING(f'   ⚠️  {branch_name} → Multiple users, using ID: {user.id}'))

            # Get date range
            earliest = AdminExpense.objects.order_by('date').first()
            latest = Expense.objects.order_by('-created_at').first()
            
            if not earliest:
                self.stdout.write(self.style.ERROR('❌ No allocation data found!'))
                return
            
            start_date = earliest.date
            end_date = latest.created_at.date() if latest else date.today()

            self.stdout.write(self.style.SUCCESS(f'\n✅ Found {len(branches)} branch(es)'))
            self.stdout.write(self.style.SUCCESS(f'✅ Date range: {start_date} to {end_date}\n'))

            daily_count = 0
            
            for idx, branch in enumerate(branches, 1):
                self.stdout.write(f'Processing branch {idx}/{len(branches)}: {branch}...', ending='')
                
                branch_user_id = branch_to_user_id.get(branch)
                
                if branch_user_id is None:
                    self.stdout.write(self.style.WARNING(f' ⚠️  Skipped (no user)'))
                    continue
                
                opening = Decimal('0.00')
                current = start_date
                branch_daily_count = 0
                
                while current <= end_date:
                    try:
                        # ============================================================
                        # ALLOCATIONS (DEBIT) - Simple date filter
                        # ============================================================
                        debit = AdminExpense.objects.filter(
                            branch=branch,
                            date=current
                        ).aggregate(total=Sum('capital'))['total'] or Decimal('0.00')
                        
                        # ============================================================
                        # EXPENSES (CREDIT) - TIMEZONE-SAFE DATE RANGE FILTER
                        # ============================================================
                        # Create date range: 00:00:00 to 23:59:59 for the current date
                        start_datetime = datetime.combine(current, datetime.min.time())
                        end_datetime = datetime.combine(current, datetime.max.time())
                        
                        # Make timezone-aware if Django uses timezones
                        from django.conf import settings
                        if settings.USE_TZ:
                            start_datetime = timezone.make_aware(start_datetime)
                            end_datetime = timezone.make_aware(end_datetime)
                        
                        # Filter expenses using datetime range
                        credit = Expense.objects.filter(
                            user_id=branch_user_id,
                            created_at__gte=start_datetime,
                            created_at__lte=end_datetime,
                            ticket_amount__isnull=False,
                            ticket_amount__gt=0,
                            is_rejected=False
                        ).aggregate(total=Sum('ticket_amount'))['total'] or Decimal('0.00')
                        
                        # ============================================================
                        # DEBUG OUTPUT (for SuryaBranch on 2026-01-05)
                        # ============================================================
                        if branch == 'SuryaBranch' and current == date(2026, 1, 5):
                            self.stdout.write(f'\n  🔍 DEBUG for {branch} on {current}:')
                            self.stdout.write(f'     User ID: {branch_user_id}')
                            self.stdout.write(f'     Date Range: {start_datetime} to {end_datetime}')
                            self.stdout.write(f'     Debit: ₹{debit}')
                            self.stdout.write(f'     Credit: ₹{credit}')
                            
                            # Show all expenses for this user on this date
                            expenses = Expense.objects.filter(
                                user_id=branch_user_id,
                                created_at__gte=start_datetime,
                                created_at__lte=end_datetime
                            )
                            
                            self.stdout.write(f'     Total expenses found: {expenses.count()}')
                            for exp in expenses:
                                self.stdout.write(f'       - Exp #{exp.id}: created={exp.created_at}, ticket_amt={exp.ticket_amount}, rejected={exp.is_rejected}')
                            
                            # Show filtered expenses (approved only)
                            approved = Expense.objects.filter(
                                user_id=branch_user_id,
                                created_at__gte=start_datetime,
                                created_at__lte=end_datetime,
                                ticket_amount__isnull=False,
                                ticket_amount__gt=0,
                                is_rejected=False
                            )
                            
                            self.stdout.write(f'     Approved expenses: {approved.count()}')
                            for exp in approved:
                                self.stdout.write(f'       ✅ Exp #{exp.id}: ₹{exp.ticket_amount}')
                        
                        # ============================================================
                        # CREATE/UPDATE DAILY BALANCE RECORD
                        # ============================================================
                        if debit > 0 or credit > 0:
                            closing = opening + debit - credit
                            
                            obj, created = DailyBranchBalance.objects.update_or_create(
                                branch=branch,
                                statement_date=current,
                                defaults={
                                    'opening_balance': opening,
                                    'debit_amount': debit,
                                    'credit_amount': credit,
                                    'closing_balance': closing,
                                    'is_finalized': True
                                }
                            )
                            
                            if branch == 'SuryaBranch' and current == date(2026, 1, 5):
                                action = "Created" if created else "Updated"
                                self.stdout.write(f'     ✅ {action}: Open=₹{opening}, Debit=₹{debit}, Credit=₹{credit}, Close=₹{closing}')
                            
                            daily_count += 1
                            branch_daily_count += 1
                            opening = closing
                        
                        current += timedelta(days=1)
                        
                    except Exception as e:
                        self.stdout.write(self.style.WARNING(f'\n⚠️  Error on {current}: {str(e)}'))
                        import traceback
                        traceback.print_exc()
                        current += timedelta(days=1)
                        continue
                
                self.stdout.write(self.style.SUCCESS(f' ✅ ({branch_daily_count} records)'))

            # ============================================================
            # CREATE MONTHLY STATEMENTS
            # ============================================================
            self.stdout.write('\nGenerating monthly statements...')
            statement_count = 0
            current = start_date.replace(day=1)
            
            while current <= end_date:
                # Calculate month end
                if current.month == 12:
                    month_end = current.replace(year=current.year + 1, month=1, day=1) - timedelta(days=1)
                else:
                    month_end = current.replace(month=current.month + 1, day=1) - timedelta(days=1)
                
                if month_end > end_date:
                    month_end = end_date
                
                for branch in branches:
                    try:
                        balances = DailyBranchBalance.objects.filter(
                            branch=branch,
                            statement_date__gte=current,
                            statement_date__lte=month_end
                        ).order_by('statement_date')
                        
                        if balances.exists():
                            first = balances.first()
                            last = balances.last()
                            
                            total_debit = balances.aggregate(Sum('debit_amount'))['debit_amount__sum'] or Decimal('0.00')
                            total_credit = balances.aggregate(Sum('credit_amount'))['credit_amount__sum'] or Decimal('0.00')
                            
                            BranchAccountStatement.objects.update_or_create(
                                branch=branch,
                                statement_from_date=current,
                                statement_to_date=month_end,
                                defaults={
                                    'total_opening_balance': first.opening_balance,
                                    'total_debit_amount': total_debit,
                                    'total_credit_amount': total_credit,
                                    'final_closing_balance': last.closing_balance,
                                }
                            )
                            statement_count += 1
                    except Exception as e:
                        self.stdout.write(self.style.WARNING(f'⚠️  Statement error for {branch}: {str(e)}'))
                        continue
                
                # Next month
                if current.month == 12:
                    current = current.replace(year=current.year + 1, month=1)
                else:
                    current = current.replace(month=current.month + 1)

            # ============================================================
            # FINAL RESULTS
            # ============================================================
            self.stdout.write(self.style.SUCCESS('\n' + '='*60))
            self.stdout.write(self.style.SUCCESS(f'✅ Daily Balances Created: {daily_count}'))
            self.stdout.write(self.style.SUCCESS(f'✅ Statements Created: {statement_count}'))
            self.stdout.write(self.style.SUCCESS('='*60 + '\n'))
            
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING('\n⚠️  Interrupted by user'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'\n❌ Error: {str(e)}'))
            import traceback
            traceback.print_exc()