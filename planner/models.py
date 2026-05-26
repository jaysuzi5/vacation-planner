import uuid
from decimal import Decimal
from functools import cached_property
from django.contrib.auth.models import User
from django.db import models
from django.db.models import Sum
from django.urls import reverse


class Vacation(models.Model):
    STATUS_PLANNING = 'planning'
    STATUS_CONSIDERING = 'considering'
    STATUS_BOOKED = 'booked'
    STATUS_TAKEN = 'taken'
    STATUS_CHOICES = [
        (STATUS_PLANNING, 'Planning'),
        (STATUS_CONSIDERING, 'Considering'),
        (STATUS_BOOKED, 'Booked'),
        (STATUS_TAKEN, 'Taken'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='vacations')
    shared_with = models.ManyToManyField(User, blank=True, related_name='shared_vacations')
    name = models.CharField(max_length=200)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PLANNING)
    notes = models.TextField(blank=True)

    # Budget
    airfare_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    lodging_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    meals_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    excursions_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    gas_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    cruise_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    car_rental_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    misc_budget = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

    # Actual (legacy columns — actuals now computed from logged Expense records)
    airfare_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    lodging_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    meals_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    excursions_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    gas_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    cruise_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    car_rental_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    misc_actual = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

    published_token = models.UUIDField(null=True, blank=True, unique=True, default=None)
    published_html = models.TextField(blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_date', '-created_at']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('vacation_detail', kwargs={'pk': self.pk})

    def can_access(self, user):
        return (
            user == self.user
            or self.shared_with.filter(pk=user.pk).exists()
            or FamilyLink.objects.filter(user=user, member=self.user).exists()
        )

    @cached_property
    def expense_totals(self):
        """Single query: expense amounts grouped by category for this vacation."""
        totals = {cat: Decimal('0.00') for cat, _ in Expense.CATEGORY_CHOICES}
        qs = Expense.objects.filter(day__vacation=self).values('category').annotate(total=Sum('amount'))
        for row in qs:
            if row['category'] in totals:
                totals[row['category']] = row['total']
        return totals

    @property
    def total_budget(self):
        return (self.airfare_budget + self.lodging_budget + self.meals_budget +
                self.excursions_budget + self.gas_budget + self.misc_budget +
                self.cruise_budget + self.car_rental_budget)

    @property
    def total_actual(self):
        return sum(self.expense_totals.values())

    @property
    def variance(self):
        return self.total_budget - self.total_actual

    @property
    def status_badge_class(self):
        return {
            self.STATUS_PLANNING: 'bg-warning text-dark',
            self.STATUS_CONSIDERING: 'bg-secondary',
            self.STATUS_BOOKED: 'bg-primary',
            self.STATUS_TAKEN: 'bg-success',
        }.get(self.status, 'bg-secondary')

    @property
    def duration_days(self):
        if self.start_date and self.end_date:
            return (self.end_date - self.start_date).days + 1
        return None

    def budget_rows(self):
        totals = self.expense_totals
        categories = [
            ('airfare',    'Airfare',    self.airfare_budget,    totals['airfare'],    'bi-airplane'),
            ('lodging',    'Lodging',    self.lodging_budget,    totals['lodging'],    'bi-house'),
            ('meals',      'Meals',      self.meals_budget,      totals['meals'],      'bi-cup-hot'),
            ('excursions', 'Excursions', self.excursions_budget, totals['excursions'], 'bi-map'),
            ('gas',        'Gas',        self.gas_budget,        totals['gas'],        'bi-fuel-pump'),
            ('cruise',     'Cruise',     self.cruise_budget,     totals['cruise'],     'bi-compass'),
            ('car_rental', 'Car Rental', self.car_rental_budget, totals['car_rental'], 'bi-car-front'),
            ('misc',       'Misc.',      self.misc_budget,       totals['misc'],       'bi-bag'),
        ]
        return [
            {
                'key': key,
                'label': label,
                'budget': budget,
                'actual': actual,
                'variance': budget - actual,
                'icon': icon,
            }
            for key, label, budget, actual, icon in categories
        ]


class Day(models.Model):
    vacation = models.ForeignKey(Vacation, on_delete=models.CASCADE, related_name='days')
    date = models.DateField()
    lodging = models.CharField(max_length=200, blank=True)
    excursion = models.CharField(max_length=300, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['date']
        unique_together = ['vacation', 'date']

    def __str__(self):
        return f"{self.vacation.name} — {self.date}"

    def get_absolute_url(self):
        return reverse('vacation_detail', kwargs={'pk': self.vacation.pk})

    def day_total(self):
        return self.expenses.aggregate(
            total=models.Sum('amount')
        )['total'] or Decimal('0.00')


class JournalEntry(models.Model):
    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name='journal_entries')
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.day} — {self.created_at:%H:%M}"

    def get_absolute_url(self):
        return reverse('day_journal', kwargs={'pk': self.day.pk})


class PhotoCategory(models.Model):
    vacation = models.ForeignKey('Vacation', on_delete=models.CASCADE, related_name='photo_categories')
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ['name']
        unique_together = ['vacation', 'name']

    def __str__(self):
        return self.name


class DayPhoto(models.Model):
    vacation = models.ForeignKey(Vacation, on_delete=models.CASCADE, related_name='photos', null=True, blank=True)
    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name='day_photos', null=True, blank=True)
    image = models.ImageField(upload_to='journal/%Y/%m/')
    caption = models.CharField(max_length=300, blank=True)
    comment = models.TextField(blank=True)
    categories = models.ManyToManyField(PhotoCategory, blank=True, related_name='photos')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'uploaded_at']

    def __str__(self):
        return f"{self.day or self.vacation} — photo"

    def get_absolute_url(self):
        if self.day_id:
            return reverse('day_journal', kwargs={'pk': self.day_id})
        return reverse('photo_album', kwargs={'pk': self.vacation_id})


class VacationSummary(models.Model):
    vacation = models.OneToOneField('Vacation', on_delete=models.CASCADE, related_name='summary')
    content = models.TextField(blank=True)
    published_token = models.UUIDField(null=True, blank=True, unique=True, default=None)
    published_html = models.TextField(blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.vacation} — summary"


class TripVideo(models.Model):
    vacation = models.ForeignKey(Vacation, on_delete=models.CASCADE, related_name='videos')
    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name='day_videos', null=True, blank=True)
    video = models.FileField(upload_to='videos/%Y/%m/')
    caption = models.CharField(max_length=300, blank=True)
    comment = models.TextField(blank=True)
    categories = models.ManyToManyField(PhotoCategory, blank=True, related_name='videos')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self):
        return f"{self.vacation} — video"

    def get_absolute_url(self):
        return reverse('video_album', kwargs={'pk': self.vacation_id})


class SiteConfig(models.Model):
    max_video_upload_mb = models.PositiveIntegerField(
        default=200,
        help_text='Maximum video upload size in megabytes.',
    )

    class Meta:
        verbose_name = 'Site Configuration'
        verbose_name_plural = 'Site Configuration'

    def __str__(self):
        return 'Site Configuration'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={'max_video_upload_mb': 200})
        return obj


class Expense(models.Model):
    CATEGORY_AIRFARE = 'airfare'
    CATEGORY_LODGING = 'lodging'
    CATEGORY_MEALS = 'meals'
    CATEGORY_EXCURSIONS = 'excursions'
    CATEGORY_GAS = 'gas'
    CATEGORY_CRUISE = 'cruise'
    CATEGORY_CAR_RENTAL = 'car_rental'
    CATEGORY_MISC = 'misc'
    CATEGORY_CHOICES = [
        (CATEGORY_AIRFARE, 'Airfare'),
        (CATEGORY_LODGING, 'Lodging'),
        (CATEGORY_MEALS, 'Meals'),
        (CATEGORY_EXCURSIONS, 'Excursions'),
        (CATEGORY_GAS, 'Gas'),
        (CATEGORY_CRUISE, 'Cruise'),
        (CATEGORY_CAR_RENTAL, 'Car Rental'),
        (CATEGORY_MISC, 'Miscellaneous'),
    ]

    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name='expenses')
    description = models.CharField(max_length=300)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['category', 'description']

    def __str__(self):
        return f"{self.description} — ${self.amount}"



    def get_absolute_url(self):
        return reverse('vacation_detail', kwargs={'pk': self.day.vacation.pk})


class VacationSavings(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='vacation_savings')
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.email} — ${self.amount}"


class SavingsContributionRange(models.Model):
    savings = models.ForeignKey(VacationSavings, on_delete=models.CASCADE, related_name='contribution_ranges')
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ['start_date']

    def __str__(self):
        end = self.end_date.isoformat() if self.end_date else 'open'
        return f"{self.savings.user.email} ${self.amount}/mo [{self.start_date}–{end}]"


class FamilyLink(models.Model):
    """Symmetric: if A links to B, B also links to A. Created/removed together."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='family_links')
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name='family_member_links')

    class Meta:
        unique_together = ['user', 'member']

    def __str__(self):
        return f"{self.user.email} ↔ {self.member.email}"
