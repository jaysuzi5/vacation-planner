import calendar as _cal
import json as _json
import uuid
from collections import defaultdict
from datetime import date as _date
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import (
    ListView, DetailView, CreateView, UpdateView, DeleteView
)
from .models import (
    Vacation, Day, Expense, JournalEntry,
    DayPhoto, PhotoCategory, TripVideo, SiteConfig,
    VacationSummary, VacationSavings, SavingsContributionRange, FamilyLink,
)
from .forms import VacationForm, DayForm, ExpenseForm
from .templatetags.notes_extras import render_notes


class OwnerRequiredMixin:
    """Enforce that the vacation (or day/expense's vacation) belongs to request.user."""

    def get_vacation(self):
        raise NotImplementedError

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        vacation = self.get_vacation()
        if vacation and vacation.user != request.user:
            raise PermissionDenied
        return response


class DashboardView(LoginRequiredMixin, ListView):
    model = Vacation
    template_name = 'planner/dashboard.html'
    context_object_name = 'vacations'

    def get_queryset(self):
        user = self.request.user
        family_pks = list(FamilyLink.objects.filter(user=user).values_list('member', flat=True))
        q = Q(user=user) | Q(shared_with=user)
        if family_pks:
            q |= Q(user__in=family_pks)
        return Vacation.objects.filter(q).distinct()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user

        # Family members — computed once, reused for trip queryset and savings
        family_pks = list(FamilyLink.objects.filter(user=user).values_list('member', flat=True))
        ctx['family_members'] = list(User.objects.filter(pk__in=family_pks)) if family_pks else []

        base = Q(user=user) | Q(shared_with=user)
        if family_pks:
            base |= Q(user__in=family_pks)
        booked = list(
            Vacation.objects.filter(base, status=Vacation.STATUS_BOOKED)
            .distinct().order_by('start_date')
        )
        planning = list(
            Vacation.objects.filter(base, status=Vacation.STATUS_PLANNING)
            .distinct().order_by(F('start_date').asc(nulls_last=True))
        )
        considering = list(
            Vacation.objects.filter(base, status=Vacation.STATUS_CONSIDERING)
            .distinct().order_by(F('start_date').asc(nulls_last=True))
        )
        taken = list(
            Vacation.objects.filter(base, status=Vacation.STATUS_TAKEN)
            .distinct().order_by('-start_date')
        )
        ctx['booked_vacations'] = booked
        ctx['planning_vacations'] = planning
        ctx['considering_vacations'] = considering
        ctx['taken_vacations'] = taken

        ctx['booked_total_budget'] = sum(v.total_budget for v in booked)
        ctx['booked_total_actual'] = sum(v.total_actual for v in booked)
        ctx['booked_remaining'] = ctx['booked_total_budget'] - ctx['booked_total_actual']

        planning_budget = sum(v.total_budget for v in planning)
        ctx['planning_total_budget'] = planning_budget
        ctx['planning_avg_budget'] = round(planning_budget / len(planning)) if planning else 0

        considering_budget = sum(v.total_budget for v in considering)
        ctx['considering_total_budget'] = considering_budget
        ctx['considering_avg_budget'] = round(considering_budget / len(considering)) if considering else 0

        taken_budget = sum(v.total_budget for v in taken)
        taken_actual = sum(v.total_actual for v in taken)
        ctx['taken_total_budget'] = taken_budget
        ctx['taken_total_actual'] = taken_actual
        ctx['taken_total_variance'] = taken_budget - taken_actual
        ctx['taken_avg_budget'] = round(taken_budget / len(taken)) if taken else 0
        ctx['taken_avg_actual'] = round(taken_actual / len(taken)) if taken else 0

        # Financial overview
        today = _date.today()
        savings_obj, _ = VacationSavings.objects.prefetch_related('contribution_ranges').get_or_create(
            user=user, defaults={'amount': Decimal('0.00')}
        )

        # Pool savings across family members
        family_savings_qs = (
            VacationSavings.objects.filter(user__in=family_pks)
                .select_related('user').prefetch_related('contribution_ranges')
            if family_pks else VacationSavings.objects.none()
        )
        family_savings_list = list(family_savings_qs)
        all_savings_objs = [savings_obj] + family_savings_list

        def _contribution_for_date(savings, target_date):
            for r in savings.contribution_ranges.all():
                if r.start_date <= target_date and (r.end_date is None or r.end_date >= target_date):
                    return r.amount
            return None

        def _pooled_contribution_for_date(target_date):
            total = Decimal('0')
            found = False
            for s in all_savings_objs:
                amt = _contribution_for_date(s, target_date)
                if amt is not None:
                    total += amt
                    found = True
            return total if found else None

        today_rate = _pooled_contribution_for_date(today)
        today_my_rate = _contribution_for_date(savings_obj, today)

        ctx['family_savings_breakdown'] = [
            (s.user, s.amount, _contribution_for_date(s, today)) for s in family_savings_list
        ]
        saved_amount = savings_obj.amount + sum(s.amount for s in family_savings_list)

        upcoming = sorted(
            booked + planning,
            key=lambda v: (v.start_date is None, v.start_date or _date.max)
        )

        savings_remaining = saved_amount
        financial_rows = []
        for v in upcoming:
            budget_needed = max(Decimal('0.00'), v.total_budget - v.total_actual)
            covered = min(savings_remaining, budget_needed)
            savings_remaining = max(Decimal('0.00'), savings_remaining - covered)
            still_needed = budget_needed - covered

            if v.start_date:
                months = (v.start_date.year - today.year) * 12 + (v.start_date.month - today.month)
                months = max(0, months)
                monthly = (still_needed / months).quantize(Decimal('0.01')) if months > 0 else still_needed
            else:
                months = None
                monthly = None

            pct_covered = int(covered / budget_needed * 100) if budget_needed > 0 else 100
            financial_rows.append({
                'vacation': v,
                'budget_needed': budget_needed,
                'covered': covered,
                'still_needed': still_needed,
                'months_until': months,
                'monthly_needed': monthly,
                'pct_covered': pct_covered,
                'pct_still': 100 - pct_covered,
                # proj_covered/shortage/pct_proj/pct_shortage filled in below
                'proj_covered': Decimal('0'),
                'shortage': still_needed,
                'pct_proj': 0,
                'pct_shortage': 100 - pct_covered,
            })

        # Minimum monthly M so the running balance never goes negative.
        # For each trip i (ordered by date): M >= max(0, (cumulative_cost_i - saved_amount) / months_i)
        # Trips in the current month (or already started) have months_until == 0 — no monthly
        # amount can fund them, but their cost still drains the pool, so they must be counted
        # in the cumulative total for every later trip.
        cumulative_needed = Decimal('0')
        total_monthly_needed = Decimal('0')
        for row in financial_rows:
            months = row['months_until']
            if months is None:
                continue
            cumulative_needed += row['budget_needed']
            if months > 0:
                required = max(Decimal('0'), (cumulative_needed - saved_amount) / months)
                if required > total_monthly_needed:
                    total_monthly_needed = required
        total_monthly_needed = total_monthly_needed.quantize(Decimal('0.01'))

        ctx['savings_amount'] = saved_amount
        ctx['financial_rows'] = financial_rows
        ctx['total_monthly_needed'] = total_monthly_needed
        ctx['savings_leftover'] = savings_remaining
        ctx['booked_still_needed'] = sum(
            r['still_needed'] for r in financial_rows if r['vacation'].status == Vacation.STATUS_BOOKED
        )
        ctx['planning_still_needed'] = sum(
            r['still_needed'] for r in financial_rows if r['vacation'].status == Vacation.STATUS_PLANNING
        )

        # Monthly contribution — pool own + family based on today's active ranges
        ctx['my_savings_amount'] = savings_obj.amount
        ctx['my_contribution_ranges'] = list(savings_obj.contribution_ranges.all())
        ctx['my_monthly_contribution'] = today_my_rate
        ctx['my_monthly_contribution_set'] = today_my_rate is not None

        monthly_contribution = today_rate
        ctx['monthly_contribution'] = monthly_contribution
        ctx['monthly_contribution_set'] = monthly_contribution is not None

        if monthly_contribution is not None:
            diff = monthly_contribution - total_monthly_needed
            diff_int = round(float(diff))
            ctx['monthly_difference'] = diff
            ctx['monthly_difference_int'] = diff_int
            ctx['monthly_difference_abs'] = abs(diff_int)

            def _sum_contributions(from_offset, to_offset):
                total = 0.0
                for i in range(from_offset, to_offset):
                    m = today.month - 1 + i
                    yr = today.year + m // 12
                    mo_num = m % 12 + 1
                    rate = _pooled_contribution_for_date(_date(yr, mo_num, 1))
                    if rate is not None:
                        total += float(rate)
                return total

            # Per-row three-way coverage: green (saved), blue (projected), red (shortage)
            actual_pool_f = float(saved_amount)
            proj_pool_f = float(saved_amount)
            prev_mo = 0
            for row in financial_rows:
                budget_f = float(row['budget_needed'])
                mo = row['months_until']
                if mo is not None and mo > prev_mo:
                    proj_pool_f += _sum_contributions(prev_mo, mo)
                    prev_mo = mo
                green_f = min(actual_pool_f, budget_f)
                actual_pool_f = max(0.0, actual_pool_f - green_f)
                proj_cover_f = min(proj_pool_f, budget_f)
                blue_f = max(0.0, proj_cover_f - green_f)
                red_f = max(0.0, budget_f - green_f - blue_f)
                proj_pool_f = max(0.0, proj_pool_f - budget_f)
                row['proj_covered'] = Decimal(str(round(blue_f, 2)))
                row['shortage'] = Decimal(str(round(red_f, 2)))
                if budget_f > 0:
                    row['pct_proj'] = round(blue_f / budget_f * 100)
                    row['pct_shortage'] = 100 - row['pct_covered'] - row['pct_proj']
                else:
                    row['pct_proj'] = 0
                    row['pct_shortage'] = 0

            trip_events = {}
            for v in booked + planning:
                if v.start_date:
                    key = (v.start_date.year, v.start_date.month)
                    cost = max(Decimal('0.00'), v.total_budget - v.total_actual)
                    if key not in trip_events:
                        trip_events[key] = {'names': [], 'cost': Decimal('0.00')}
                    trip_events[key]['names'].append(v.name)
                    trip_events[key]['cost'] += cost

            trip_dates = [v.start_date for v in booked + planning if v.start_date]
            if trip_dates:
                last_date = max(trip_dates)
                end_year, end_month = last_date.year, last_date.month + 1
                if end_month > 12:
                    end_year, end_month = end_year + 1, 1

                balance = float(saved_amount)
                proj_labels, proj_balances, proj_trip_markers = [], [], []
                cur_year, cur_month, idx = today.year, today.month, 0

                while (cur_year, cur_month) <= (end_year, end_month):
                    if idx > 0:
                        month_rate = _pooled_contribution_for_date(_date(cur_year, cur_month, 1))
                        if month_rate is not None:
                            balance += float(month_rate)
                    key = (cur_year, cur_month)
                    if key in trip_events:
                        balance -= float(trip_events[key]['cost'])
                        proj_trip_markers.append({
                            'index': idx,
                            'names': trip_events[key]['names'],
                            'cost': round(float(trip_events[key]['cost']), 2),
                        })
                    proj_labels.append(f"{_cal.month_abbr[cur_month]} {cur_year}")
                    proj_balances.append(round(balance, 2))
                    cur_month += 1
                    if cur_month > 12:
                        cur_year, cur_month = cur_year + 1, 1
                    idx += 1

                ctx['projection_json'] = _json.dumps({
                    'labels': proj_labels,
                    'balances': proj_balances,
                    'trip_markers': proj_trip_markers,
                })
            else:
                ctx['projection_json'] = None
        else:
            ctx['monthly_difference'] = None
            ctx['projection_json'] = None

        return ctx


class VacationDetailView(LoginRequiredMixin, DetailView):
    model = Vacation
    template_name = 'planner/vacation_detail.html'
    context_object_name = 'vacation'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.can_access(self.request.user):
            raise PermissionDenied
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        vacation = self.object
        days = vacation.days.prefetch_related('expenses').all()
        ctx['days'] = days
        ctx['budget_rows'] = vacation.budget_rows()
        ctx['shared_users'] = list(vacation.shared_with.all())
        ctx['is_owner'] = vacation.user == self.request.user

        by_cat = defaultdict(list)
        for day in days:
            for exp in day.expenses.all():
                by_cat[exp.category].append({
                    'date': day.date.strftime('%b %-d, %Y'),
                    'description': exp.description,
                    'amount': float(exp.amount),
                    'notes': exp.notes,
                })
        ctx['expenses_by_category_json'] = _json.dumps(dict(by_cat))
        return ctx


class VacationCreateView(LoginRequiredMixin, CreateView):
    model = Vacation
    form_class = VacationForm
    template_name = 'planner/vacation_form.html'

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['form_title'] = 'New Vacation'
        ctx['submit_label'] = 'Create Vacation'
        return ctx


class VacationEditView(LoginRequiredMixin, UpdateView):
    model = Vacation
    form_class = VacationForm
    template_name = 'planner/vacation_form.html'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.can_access(self.request.user):
            raise PermissionDenied
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['form_title'] = f'Edit — {self.object.name}'
        ctx['submit_label'] = 'Save Changes'
        return ctx


class VacationDeleteView(LoginRequiredMixin, DeleteView):
    model = Vacation
    template_name = 'planner/confirm_delete.html'
    success_url = reverse_lazy('dashboard')

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.user != self.request.user:
            raise PermissionDenied
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['item_name'] = str(self.object)
        ctx['cancel_url'] = self.object.get_absolute_url()
        return ctx


# ── Day views ────────────────────────────────────────────────────────────────

class DayCreateView(LoginRequiredMixin, CreateView):
    model = Day
    form_class = DayForm
    template_name = 'planner/day_form.html'

    def _get_vacation(self):
        if not hasattr(self, '_vacation'):
            self._vacation = Vacation.objects.get(pk=self.kwargs['vacation_pk'])
            if not self._vacation.can_access(self.request.user):
                raise PermissionDenied
        return self._vacation

    def form_valid(self, form):
        form.instance.vacation = self._get_vacation()
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['vacation'] = self._get_vacation()
        ctx['form_title'] = 'Add Day'
        ctx['submit_label'] = 'Add Day'
        return ctx


class DayEditView(LoginRequiredMixin, UpdateView):
    model = Day
    form_class = DayForm
    template_name = 'planner/day_form.html'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.vacation.can_access(self.request.user):
            raise PermissionDenied
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['vacation'] = self.object.vacation
        ctx['form_title'] = f'Edit Day — {self.object.date}'
        ctx['submit_label'] = 'Save Day'
        return ctx


class DayDeleteView(LoginRequiredMixin, DeleteView):
    model = Day
    template_name = 'planner/confirm_delete.html'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.vacation.can_access(self.request.user):
            raise PermissionDenied
        return obj

    def get_success_url(self):
        return self.object.vacation.get_absolute_url()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['item_name'] = f'Day — {self.object.date}'
        ctx['cancel_url'] = self.object.vacation.get_absolute_url()
        return ctx


# ── Expense views ─────────────────────────────────────────────────────────────

class ExpenseCreateView(LoginRequiredMixin, CreateView):
    model = Expense
    form_class = ExpenseForm
    template_name = 'planner/expense_form.html'

    def _get_day(self):
        if not hasattr(self, '_day'):
            self._day = Day.objects.select_related('vacation').get(pk=self.kwargs['day_pk'])
            if not self._day.vacation.can_access(self.request.user):
                raise PermissionDenied
        return self._day

    def form_valid(self, form):
        form.instance.day = self._get_day()
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['day'] = self._get_day()
        ctx['form_title'] = f'Add Expense — {self._get_day().date}'
        ctx['submit_label'] = 'Add Expense'
        return ctx


class ExpenseEditView(LoginRequiredMixin, UpdateView):
    model = Expense
    form_class = ExpenseForm
    template_name = 'planner/expense_form.html'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.day.vacation.can_access(self.request.user):
            raise PermissionDenied
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['day'] = self.object.day
        ctx['form_title'] = f'Edit Expense — {self.object.description}'
        ctx['submit_label'] = 'Save Expense'
        ctx['expense_pk'] = self.object.pk
        return ctx


class ExpenseDeleteView(LoginRequiredMixin, DeleteView):
    model = Expense
    template_name = 'planner/confirm_delete.html'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.day.vacation.can_access(self.request.user):
            raise PermissionDenied
        return obj

    def get_success_url(self):
        return self.object.day.vacation.get_absolute_url()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['item_name'] = f'Expense — {self.object.description}'
        ctx['cancel_url'] = self.object.day.vacation.get_absolute_url()
        return ctx


# ── Sharing ───────────────────────────────────────────────────────────────────

class ShareVacationView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk, user=request.user)
        action = request.POST.get('action')
        if action == 'add':
            email = request.POST.get('email', '').strip()
            try:
                target = User.objects.get(email__iexact=email)
                if target == request.user:
                    messages.warning(request, "Can't share a trip with yourself.")
                else:
                    vacation.shared_with.add(target)
            except User.DoesNotExist:
                messages.error(request, f"No account found for {email}.")
        elif action == 'remove':
            user_id = request.POST.get('user_id')
            vacation.shared_with.remove(user_id)
        return redirect(vacation.get_absolute_url())


# ── Family ────────────────────────────────────────────────────────────────────

class FamilySettingsView(LoginRequiredMixin, View):
    def post(self, request):
        action = request.POST.get('action')
        if action == 'add':
            email = request.POST.get('email', '').strip()
            try:
                target = User.objects.get(email__iexact=email)
                if target == request.user:
                    messages.warning(request, "Can't add yourself as a family member.")
                elif FamilyLink.objects.filter(user=request.user, member=target).exists():
                    messages.info(request, f"{target.email} is already a family member.")
                else:
                    FamilyLink.objects.create(user=request.user, member=target)
                    FamilyLink.objects.get_or_create(user=target, member=request.user)
                    messages.success(request, f"Added {target.email} as a family member.")
            except User.DoesNotExist:
                messages.error(request, f"No account found for {email}.")
        elif action == 'remove':
            member_id = request.POST.get('member_id')
            FamilyLink.objects.filter(user=request.user, member_id=member_id).delete()
            FamilyLink.objects.filter(user_id=member_id, member=request.user).delete()
        return redirect(reverse('dashboard'))


# ── Savings ───────────────────────────────────────────────────────────────────

class UpdateSavingsView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            amount = Decimal(request.POST.get('amount', '0'))
        except InvalidOperation:
            amount = Decimal('0.00')

        obj, _ = VacationSavings.objects.get_or_create(user=request.user)
        obj.amount = max(Decimal('0.00'), amount)
        obj.save()

        # Rebuild contribution ranges from numbered POST fields
        obj.contribution_ranges.all().delete()
        i = 0
        while True:
            start_raw = request.POST.get(f'range_start_{i}', '').strip()
            if not start_raw:
                break
            end_raw = request.POST.get(f'range_end_{i}', '').strip()
            amount_raw = request.POST.get(f'range_amount_{i}', '').strip()
            try:
                start = _date.fromisoformat(start_raw)
                end = _date.fromisoformat(end_raw) if end_raw else None
                range_amount = Decimal(amount_raw) if amount_raw else None
                if range_amount is not None and range_amount >= 0:
                    SavingsContributionRange.objects.create(
                        savings=obj,
                        start_date=start,
                        end_date=end,
                        amount=range_amount,
                    )
            except (ValueError, InvalidOperation):
                pass
            i += 1

        return redirect(reverse('dashboard'))


# ── Offline / PWA API ─────────────────────────────────────────────────────────

class ExpenseCreateApiView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            data = _json.loads(request.body)
            day = Day.objects.select_related('vacation').get(pk=int(data['day_pk']))
            if not day.vacation.can_access(request.user):
                return JsonResponse({'error': 'forbidden'}, status=403)
            form = ExpenseForm({
                'description': data.get('description', ''),
                'category': data.get('category', ''),
                'amount': data.get('amount', ''),
            })
            if form.is_valid():
                expense = form.save(commit=False)
                expense.day = day
                expense.save()
                return JsonResponse({'id': expense.pk, 'status': 'ok'})
            return JsonResponse({'errors': form.errors}, status=400)
        except (KeyError, ValueError, Day.DoesNotExist) as e:
            return JsonResponse({'error': str(e)}, status=400)


# ── Journal & Photos ──────────────────────────────────────────────────────────

class JournalEntryApiView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            data = _json.loads(request.body)
            day = Day.objects.select_related('vacation').get(pk=int(data['day_pk']))
            if not day.vacation.can_access(request.user):
                return JsonResponse({'error': 'forbidden'}, status=403)
            text = data.get('text', '').strip()
            if not text:
                return JsonResponse({'error': 'text required'}, status=400)
            entry = JournalEntry.objects.create(day=day, text=text)
            return JsonResponse({'id': entry.pk, 'status': 'ok'})
        except (KeyError, ValueError, Day.DoesNotExist) as e:
            return JsonResponse({'error': str(e)}, status=400)


def _uploaded_images(request):
    imgs = request.FILES.getlist('image')
    limit = settings.MAX_PHOTO_UPLOAD_COUNT
    if not imgs:
        messages.warning(request, 'No file selected.')
        return []
    if len(imgs) > limit:
        messages.warning(request, f'You can upload at most {limit} photos at a time.')
        return []
    return imgs


def _photos_added_msg(n):
    return 'Photo added.' if n == 1 else f'{n} photos added.'


class DayJournalView(LoginRequiredMixin, View):
    def _get_day(self, request, pk):
        day = get_object_or_404(Day.objects.select_related('vacation'), pk=pk)
        if not day.vacation.can_access(request.user):
            raise PermissionDenied
        return day

    def get(self, request, pk):
        day = self._get_day(request, pk)
        return render(request, 'planner/day_journal.html', {
            'day': day,
            'vacation': day.vacation,
            'journal_entries': day.journal_entries.all(),
            'photos': day.day_photos.all(),
            'is_owner': day.vacation.user == request.user,
            'max_photo_upload': settings.MAX_PHOTO_UPLOAD_COUNT,
        })

    def post(self, request, pk):
        day = self._get_day(request, pk)
        action = request.POST.get('action')
        if action == 'journal':
            text = request.POST.get('text', '').strip()
            if text:
                JournalEntry.objects.create(day=day, text=text)
                messages.success(request, 'Entry added.')
            else:
                messages.warning(request, 'Entry cannot be blank.')
        elif action == 'upload':
            imgs = _uploaded_images(request)
            if imgs:
                for img in imgs:
                    DayPhoto.objects.create(
                        vacation=day.vacation,
                        day=day,
                        image=img,
                        caption=request.POST.get('caption', ''),
                        comment=request.POST.get('comment', ''),
                    )
                messages.success(request, _photos_added_msg(len(imgs)))
        return redirect('day_journal', pk=day.pk)


class DayPhotoDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        photo = get_object_or_404(
            DayPhoto.objects.select_related('day__vacation', 'vacation'), pk=pk
        )
        vacation = photo.vacation or (photo.day.vacation if photo.day else None)
        if not vacation or not vacation.can_access(request.user):
            raise PermissionDenied
        day_pk = photo.day_id
        next_url = request.POST.get('next', '')
        photo.image.delete(save=False)
        photo.delete()
        messages.success(request, 'Photo deleted.')
        if next_url:
            return redirect(next_url)
        if day_pk:
            return redirect('day_journal', pk=day_pk)
        return redirect('photo_album', pk=vacation.pk)


class JournalEntryDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        entry = get_object_or_404(JournalEntry.objects.select_related('day__vacation'), pk=pk)
        if not entry.day.vacation.can_access(request.user):
            raise PermissionDenied
        day_pk = entry.day.pk
        entry.delete()
        messages.success(request, 'Entry deleted.')
        return redirect('day_journal', pk=day_pk)


class VacationRecapView(LoginRequiredMixin, View):
    def get(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if not vacation.can_access(request.user):
            raise PermissionDenied
        days = vacation.days.prefetch_related(
            'expenses', 'journal_entries', 'day_photos'
        ).all()
        return render(request, 'planner/vacation_recap.html', {
            'vacation': vacation,
            'days': days,
            'budget_rows': vacation.budget_rows(),
        })


class PhotoAlbumView(LoginRequiredMixin, View):
    def _get_vacation(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if not vacation.can_access(request.user):
            raise PermissionDenied
        return vacation

    def get(self, request, pk):
        vacation = self._get_vacation(request, pk)
        photos = (
            DayPhoto.objects
            .filter(vacation=vacation)
            .prefetch_related('categories', 'day')
            .order_by('sort_order', 'uploaded_at')
        )
        categories = vacation.photo_categories.all()
        return render(request, 'planner/trip_album.html', {
            'vacation': vacation,
            'photos': photos,
            'categories': categories,
            'is_owner': vacation.user == request.user,
            'max_photo_upload': settings.MAX_PHOTO_UPLOAD_COUNT,
        })

    def post(self, request, pk):
        vacation = self._get_vacation(request, pk)
        imgs = _uploaded_images(request)
        if imgs:
            for img in imgs:
                photo = DayPhoto.objects.create(
                    vacation=vacation,
                    image=img,
                    caption=request.POST.get('caption', '').strip(),
                    comment=request.POST.get('comment', '').strip(),
                )
                _apply_categories(photo, vacation, request.POST)
            messages.success(request, _photos_added_msg(len(imgs)))
        return redirect('photo_album', pk=vacation.pk)


class ReorderPhotosView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if not vacation.can_access(request.user):
            raise PermissionDenied
        try:
            data = _json.loads(request.body)
            order = data.get('order', [])
        except (ValueError, KeyError):
            return JsonResponse({'error': 'invalid'}, status=400)
        for i, photo_pk in enumerate(order):
            DayPhoto.objects.filter(pk=photo_pk, vacation=vacation).update(sort_order=i)
        return JsonResponse({'ok': True})


class PhotoEditView(LoginRequiredMixin, View):
    def post(self, request, pk):
        photo = get_object_or_404(
            DayPhoto.objects.select_related('vacation'), pk=pk
        )
        if not photo.vacation or not photo.vacation.can_access(request.user):
            raise PermissionDenied
        photo.caption = request.POST.get('caption', '').strip()
        photo.comment = request.POST.get('comment', '').strip()
        photo.save(update_fields=['caption', 'comment'])
        photo.categories.clear()
        _apply_categories(photo, photo.vacation, request.POST)
        messages.success(request, 'Photo updated.')
        next_url = request.POST.get('next', '')
        if next_url:
            return redirect(next_url)
        return redirect('photo_album', pk=photo.vacation_id)


def _apply_categories(media_obj, vacation, post_data):
    for cat_id in post_data.getlist('category_ids'):
        try:
            cat = PhotoCategory.objects.get(pk=int(cat_id), vacation=vacation)
            media_obj.categories.add(cat)
        except (PhotoCategory.DoesNotExist, ValueError):
            pass
    new_name = post_data.get('new_category', '').strip()
    if new_name:
        cat, _ = PhotoCategory.objects.get_or_create(vacation=vacation, name=new_name)
        media_obj.categories.add(cat)


class VideoAlbumView(LoginRequiredMixin, View):
    def _get_vacation(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if not vacation.can_access(request.user):
            raise PermissionDenied
        return vacation

    def get(self, request, pk):
        vacation = self._get_vacation(request, pk)
        videos = (
            TripVideo.objects
            .filter(vacation=vacation)
            .prefetch_related('categories', 'day')
            .order_by('uploaded_at')
        )
        categories = vacation.photo_categories.all()
        max_mb = SiteConfig.get().max_video_upload_mb
        return render(request, 'planner/trip_video_album.html', {
            'vacation': vacation,
            'videos': videos,
            'categories': categories,
            'is_owner': vacation.user == request.user,
            'max_video_mb': max_mb,
        })

    def post(self, request, pk):
        vacation = self._get_vacation(request, pk)
        vid = request.FILES.get('video')
        if not vid:
            messages.warning(request, 'No file selected.')
            return redirect('video_album', pk=vacation.pk)

        max_bytes = SiteConfig.get().max_video_upload_mb * 1024 * 1024
        if vid.size > max_bytes:
            max_mb = SiteConfig.get().max_video_upload_mb
            messages.error(request, f'Video exceeds the {max_mb} MB limit.')
            return redirect('video_album', pk=vacation.pk)

        video = TripVideo.objects.create(
            vacation=vacation,
            video=vid,
            caption=request.POST.get('caption', '').strip(),
            comment=request.POST.get('comment', '').strip(),
        )
        _apply_categories(video, vacation, request.POST)
        messages.success(request, 'Video added.')
        return redirect('video_album', pk=vacation.pk)


class VideoEditView(LoginRequiredMixin, View):
    def post(self, request, pk):
        video = get_object_or_404(TripVideo.objects.select_related('vacation'), pk=pk)
        if not video.vacation.can_access(request.user):
            raise PermissionDenied
        video.caption = request.POST.get('caption', '').strip()
        video.comment = request.POST.get('comment', '').strip()
        video.save(update_fields=['caption', 'comment'])
        video.categories.clear()
        _apply_categories(video, video.vacation, request.POST)
        messages.success(request, 'Video updated.')
        next_url = request.POST.get('next', '')
        if next_url:
            return redirect(next_url)
        return redirect('video_album', pk=video.vacation_id)


class VideoDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        video = get_object_or_404(TripVideo.objects.select_related('vacation'), pk=pk)
        if not video.vacation.can_access(request.user):
            raise PermissionDenied
        next_url = request.POST.get('next', '')
        vacation_pk = video.vacation_id
        video.video.delete(save=False)
        video.delete()
        messages.success(request, 'Video deleted.')
        if next_url:
            return redirect(next_url)
        return redirect('video_album', pk=vacation_pk)


class PublishJournalView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied

        days = (
            vacation.days
            .prefetch_related('journal_entries', 'day_photos__categories')
            .order_by('date')
        )

        if not vacation.published_token:
            vacation.published_token = uuid.uuid4()

        public_url = request.build_absolute_uri(
            reverse('journal_public', kwargs={'token': vacation.published_token})
        )
        html = render_to_string('planner/published_journal.html', {
            'vacation': vacation,
            'days': days,
            'public_url': public_url,
        }, request=request)

        vacation.published_html = html
        vacation.published_at = timezone.now()
        vacation.save(update_fields=['published_token', 'published_html', 'published_at'])

        messages.success(request, 'Journal published. Anyone with the link can view it.')
        return redirect('vacation_detail', pk=vacation.pk)


class UnpublishJournalView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        vacation.published_token = None
        vacation.published_html = ''
        vacation.published_at = None
        vacation.save(update_fields=['published_token', 'published_html', 'published_at'])
        messages.success(request, 'Journal unpublished.')
        return redirect('vacation_detail', pk=vacation.pk)


class PublicJournalView(View):
    def get(self, request, token):
        vacation = get_object_or_404(
            Vacation,
            published_token=token,
            published_at__isnull=False,
        )
        if not vacation.published_html:
            return HttpResponse('<h1>Not found</h1>', status=404)
        return HttpResponse(vacation.published_html, content_type='text/html; charset=utf-8')


# ── Vacation Summary ──────────────────────────────────────────────────────────

class VacationSummaryEditView(LoginRequiredMixin, View):
    def _get_vacation(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        return vacation

    def get(self, request, pk):
        vacation = self._get_vacation(request, pk)
        summary, _ = VacationSummary.objects.get_or_create(vacation=vacation)
        photos = DayPhoto.objects.filter(vacation=vacation).order_by('uploaded_at')
        videos = TripVideo.objects.filter(vacation=vacation).order_by('uploaded_at')
        return render(request, 'planner/vacation_summary_edit.html', {
            'vacation': vacation,
            'summary': summary,
            'photos': photos,
            'videos': videos,
        })

    def post(self, request, pk):
        vacation = self._get_vacation(request, pk)
        summary, _ = VacationSummary.objects.get_or_create(vacation=vacation)
        summary.content = request.POST.get('content', '')
        summary.save(update_fields=['content', 'updated_at'])
        messages.success(request, 'Summary saved.')
        return redirect('vacation_summary', pk=vacation.pk)


class SummaryItineraryTemplateView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        days = vacation.days.prefetch_related('journal_entries').order_by('date')
        parts = []
        if vacation.notes:
            parts.append(f'{render_notes(vacation.notes)}\n')
        for day in days:
            parts.append(f'<h2>{day.date.strftime("%A, %B %-d, %Y")}</h2>\n')
            if day.lodging:
                parts.append(f'<p><strong>Lodging:</strong> {day.lodging}</p>\n')
            if day.excursion:
                parts.append(f'<p><strong>Excursion:</strong> {day.excursion}</p>\n')
            if day.notes:
                parts.append(f'{render_notes(day.notes)}\n')
            for entry in day.journal_entries.all():
                parts.append(f'<p>{entry.text}</p>\n')
            parts.append('\n')
        return JsonResponse({'html': ''.join(parts)})


class PublishSummaryView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        summary, _ = VacationSummary.objects.get_or_create(vacation=vacation)
        if not summary.published_token:
            summary.published_token = uuid.uuid4()
        photos = (
            DayPhoto.objects.filter(vacation=vacation)
            .prefetch_related('categories').order_by('uploaded_at')
        )
        videos = (
            TripVideo.objects.filter(vacation=vacation)
            .prefetch_related('categories').order_by('uploaded_at')
        )
        public_url = request.build_absolute_uri(
            reverse('summary_public', kwargs={'token': summary.published_token})
        )
        html = render_to_string('planner/published_summary.html', {
            'vacation': vacation,
            'summary': summary,
            'photos': photos,
            'videos': videos,
            'public_url': public_url,
        }, request=request)
        summary.published_html = html
        summary.published_at = timezone.now()
        summary.save(update_fields=['published_token', 'published_html', 'published_at'])
        messages.success(request, 'Summary published.')
        return redirect('vacation_summary', pk=vacation.pk)


class UnpublishSummaryView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        summary = get_object_or_404(VacationSummary, vacation=vacation)
        summary.published_token = None
        summary.published_html = ''
        summary.published_at = None
        summary.save(update_fields=['published_token', 'published_html', 'published_at'])
        messages.success(request, 'Summary unpublished.')
        return redirect('vacation_summary', pk=vacation.pk)


class PublicSummaryView(View):
    def get(self, request, token):
        summary = get_object_or_404(
            VacationSummary,
            published_token=token,
            published_at__isnull=False,
        )
        vacation = summary.vacation
        photos = DayPhoto.objects.filter(vacation=vacation).prefetch_related('categories').order_by('uploaded_at')
        videos = TripVideo.objects.filter(vacation=vacation).prefetch_related('categories').order_by('uploaded_at')
        return render(request, 'planner/published_summary.html', {
            'vacation': vacation,
            'summary': summary,
            'photos': photos,
            'videos': videos,
        })


class PublicSummaryPhotosView(View):
    def get(self, request, token):
        summary = get_object_or_404(VacationSummary, published_token=token, published_at__isnull=False)
        vacation = summary.vacation
        photos = list(DayPhoto.objects.filter(vacation=vacation).prefetch_related('categories').order_by('uploaded_at'))
        seen_ids = set()
        categories = []
        for p in photos:
            for c in p.categories.all():
                if c.id not in seen_ids:
                    seen_ids.add(c.id)
                    categories.append(c)
        categories.sort(key=lambda c: c.name)
        return render(request, 'planner/public_photo_album.html', {
            'vacation': vacation,
            'photos': photos,
            'token': token,
            'categories': categories,
        })


class PublicSummaryVideosView(View):
    def get(self, request, token):
        summary = get_object_or_404(VacationSummary, published_token=token, published_at__isnull=False)
        vacation = summary.vacation
        videos = list(TripVideo.objects.filter(vacation=vacation).prefetch_related('categories').order_by('uploaded_at'))
        seen_ids = set()
        categories = []
        for v in videos:
            for c in v.categories.all():
                if c.id not in seen_ids:
                    seen_ids.add(c.id)
                    categories.append(c)
        categories.sort(key=lambda c: c.name)
        return render(request, 'planner/public_video_album.html', {
            'vacation': vacation,
            'videos': videos,
            'token': token,
            'categories': categories,
        })
