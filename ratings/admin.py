from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from django.utils.html import format_html

from .models import Branch, Employee, Rating, SupervisorRating


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'location', 'supervisor', 'employee_count', 'created_at')
    list_select_related = ('supervisor',)
    search_fields = ('name', 'location', 'supervisor__username')
    autocomplete_fields = ('supervisor',)

    @admin.display(description='Employees')
    def employee_count(self, obj):
        return obj.employees.filter(is_active=True).count()


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'branch', 'position', 'hired_date', 'is_active')
    list_filter = ('branch', 'is_active')
    search_fields = ('first_name', 'last_name', 'email')
    list_select_related = ('branch',)
    list_editable = ('is_active',)
    date_hierarchy = 'hired_date'
    fieldsets = (
        (None, {'fields': ('first_name', 'last_name', 'email')}),
        ('Assignment', {'fields': ('branch', 'position', 'hired_date', 'is_active')}),
    )


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ('employee', 'score_badge', 'late', 'absent', 'good_performance', 'complaint', 'supervisor', 'date', 'notes_preview')
    list_filter = ('score', 'late', 'absent', 'good_performance', 'complaint', 'date', 'employee__branch')
    search_fields = ('employee__first_name', 'employee__last_name', 'supervisor__username')
    list_select_related = ('employee', 'supervisor', 'employee__branch')
    date_hierarchy = 'date'
    readonly_fields = ('created_at',)
    fieldsets = (
        (None, {'fields': ('employee', 'supervisor', 'date', 'score')}),
        ('Flags', {'fields': ('late', 'absent', 'good_performance', 'complaint')}),
        ('Notes', {'fields': ('notes', 'created_at')}),
    )

    @admin.display(description='Score')
    def score_badge(self, obj):
        colors = {1: '#e74c3c', 2: '#e67e22', 3: '#f1c40f', 4: '#2ecc71', 5: '#27ae60'}
        color = colors.get(obj.score, '#999')
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:4px;">{}/5</span>',
            color, obj.score,
        )

    @admin.display(description='Notes')
    def notes_preview(self, obj):
        return obj.notes[:60] + '…' if len(obj.notes) > 60 else obj.notes


@admin.register(SupervisorRating)
class SupervisorRatingAdmin(admin.ModelAdmin):
    list_display = ('supervisor', 'score_badge', 'rated_by', 'date', 'notes_preview')
    list_filter = ('score', 'date')
    search_fields = ('supervisor__username', 'supervisor__first_name', 'supervisor__last_name')
    list_select_related = ('supervisor', 'rated_by')
    date_hierarchy = 'date'
    readonly_fields = ('created_at',)

    @admin.display(description='Score')
    def score_badge(self, obj):
        colors = {1: '#e74c3c', 2: '#e67e22', 3: '#f1c40f', 4: '#2ecc71', 5: '#27ae60'}
        color = colors.get(obj.score, '#999')
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:4px;">{}/5</span>',
            color, obj.score,
        )

    @admin.display(description='Notes')
    def notes_preview(self, obj):
        return obj.notes[:60] + '…' if len(obj.notes) > 60 else obj.notes


# Inline to show a user's supervised branch on the User admin page
class BranchInline(admin.TabularInline):
    model = Branch
    fk_name = 'supervisor'
    fields = ('name', 'location')
    extra = 0
    verbose_name = 'Supervised branch'
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class UserAdmin(BaseUserAdmin):
    inlines = BaseUserAdmin.inlines + (BranchInline,)
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff', 'supervised_branch_name')
    search_fields = ('username', 'first_name', 'last_name', 'email')

    @admin.display(description='Branch')
    def supervised_branch_name(self, obj):
        try:
            return obj.supervised_branch.name
        except Branch.DoesNotExist:
            return '—'


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
