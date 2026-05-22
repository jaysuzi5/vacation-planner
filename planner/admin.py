from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import reverse
from .models import Vacation, Day, Expense, SiteConfig


class ExpenseInline(admin.TabularInline):
    model = Expense
    extra = 1


class DayInline(admin.StackedInline):
    model = Day
    extra = 0
    show_change_link = True


@admin.register(Vacation)
class VacationAdmin(admin.ModelAdmin):
    list_display = ['name', 'user', 'status', 'start_date', 'end_date', 'total_budget', 'total_actual']
    list_filter = ['status', 'user']
    search_fields = ['name', 'user__email']
    inlines = [DayInline]
    readonly_fields = ['created_at', 'updated_at']


@admin.register(Day)
class DayAdmin(admin.ModelAdmin):
    list_display = ['date', 'vacation', 'lodging', 'excursion']
    list_filter = ['vacation__user']
    search_fields = ['vacation__name', 'lodging', 'excursion']
    inlines = [ExpenseInline]


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ['description', 'category', 'amount', 'day']
    list_filter = ['category', 'day__vacation__user']
    search_fields = ['description', 'day__vacation__name']


@admin.register(SiteConfig)
class SiteConfigAdmin(admin.ModelAdmin):
    fields = ['max_video_upload_mb']

    def has_add_permission(self, request):
        return not SiteConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj, _ = SiteConfig.objects.get_or_create(pk=1, defaults={'max_video_upload_mb': 200})
        return HttpResponseRedirect(
            reverse('admin:planner_siteconfig_change', args=[obj.pk])
        )
