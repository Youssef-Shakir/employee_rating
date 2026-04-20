from functools import wraps

from io import StringIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.models import User
from django.contrib.auth.views import redirect_to_login
from django.core.management import call_command
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import (
    CreateView, DeleteView, DetailView, ListView, UpdateView,
)

from .forms import (
    BranchForm, DailyRatingRowForm, EmployeeForm,
    RatingForm, ReportFilterForm,
    SupervisorRatingForm, SupervisorCreationForm,
)
from .models import Branch, Employee, Rating, SupervisorRating


# =============================================================================
# Permission building blocks
# =============================================================================

class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """CBV mixin — allows only staff/admin users; returns 403 for logged-in non-staff."""
    raise_exception = True

    def test_func(self):
        return self.request.user.is_staff


class BranchAccessMixin(LoginRequiredMixin):
    """
    CBV mixin for views that both staff and supervisors can reach, but with
    different data scopes.

    After dispatch:
      - self.supervisor_branch is the Branch the logged-in supervisor manages.
      - For staff users, self.supervisor_branch is None (they see everything).
      - If a non-staff user has no supervised branch, they are redirected to the
        dashboard with an error message — they cannot proceed.
    """

    supervisor_branch = None  # safe sentinel before dispatch runs

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_staff:
            try:
                self.supervisor_branch = request.user.supervised_branch
            except Branch.DoesNotExist:
                messages.error(request, 'You are not assigned as a supervisor to any branch.')
                return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)


def branch_access_required(view_func):
    """
    Decorator equivalent of BranchAccessMixin for function-based views.

    Injects a ``supervisor_branch`` keyword argument into the view:
      - Branch instance for supervisors.
      - None for staff (full access).
    Redirects unauthenticated users to the login page; redirects authenticated
    users with no branch to the dashboard with an error.
    """
    @wraps(view_func)
    def _wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            try:
                kwargs['supervisor_branch'] = request.user.supervised_branch
            except Branch.DoesNotExist:
                messages.error(request, 'You are not assigned as a supervisor to any branch.')
                return redirect('dashboard')
        else:
            kwargs['supervisor_branch'] = None
        return view_func(request, *args, **kwargs)
    return _wrapper


# =============================================================================
# Shared queryset helper
# =============================================================================

def _scoped_employee_qs(supervisor_branch):
    """Return active employees, scoped to supervisor_branch when not None."""
    qs = Employee.objects.select_related('branch').filter(is_active=True)
    if supervisor_branch is not None:
        qs = qs.filter(branch=supervisor_branch)
    return qs


# =============================================================================
# Dashboard
# =============================================================================

@login_required
def dashboard(request):
    user = request.user

    if user.is_staff:
        branches = Branch.objects.prefetch_related('employees').select_related('supervisor')
        employees = Employee.objects.select_related('branch').filter(is_active=True)
        recent_ratings = (
            Rating.objects
            .select_related('employee', 'supervisor')
            .order_by('-date', '-created_at')[:10]
        )
        return render(request, 'ratings/dashboard.html', {
            'is_admin': True,
            'branches': branches,
            'employees': employees,
            'recent_ratings': recent_ratings,
            'total_branches': branches.count(),
            'total_employees': employees.count(),
            'total_ratings': Rating.objects.count(),
        })

    try:
        branch = user.supervised_branch
    except Branch.DoesNotExist:
        messages.warning(request, 'You are not assigned as a supervisor to any branch.')
        return render(request, 'ratings/dashboard.html', {'no_branch': True})

    today = timezone.now().date()
    employees = (
        Employee.objects
        .filter(branch=branch, is_active=True)
        .annotate(avg_score=Avg('ratings__score'), rating_count=Count('ratings'))
    )
    rated_today = set(
        Rating.objects.filter(supervisor=user, date=today).values_list('employee_id', flat=True)
    )
    recent_ratings = (
        Rating.objects
        .filter(employee__branch=branch)
        .select_related('employee', 'supervisor')
        .order_by('-date', '-created_at')[:20]
    )
    return render(request, 'ratings/dashboard.html', {
        'is_admin': False,
        'branch': branch,
        'employees': employees,
        'rated_today': rated_today,
        'recent_ratings': recent_ratings,
        'today': today,
    })


# =============================================================================
# Branch CRUD  (create / update / delete — staff only)
# =============================================================================

class BranchListView(BranchAccessMixin, ListView):
    model = Branch
    template_name = 'ratings/branch_list.html'
    context_object_name = 'branches'

    def get_queryset(self):
        qs = Branch.objects.select_related('supervisor').annotate(employee_count=Count('employees'))
        if self.supervisor_branch is not None:
            qs = qs.filter(pk=self.supervisor_branch.pk)
        return qs


class BranchCreateView(StaffRequiredMixin, CreateView):
    model = Branch
    form_class = BranchForm
    template_name = 'ratings/branch_form.html'
    success_url = reverse_lazy('branch-list')

    def form_valid(self, form):
        messages.success(self.request, f'Branch "{form.instance.name}" created.')
        return super().form_valid(form)


class BranchUpdateView(StaffRequiredMixin, UpdateView):
    model = Branch
    form_class = BranchForm
    template_name = 'ratings/branch_form.html'
    success_url = reverse_lazy('branch-list')

    def form_valid(self, form):
        messages.success(self.request, f'Branch "{form.instance.name}" updated.')
        return super().form_valid(form)


class BranchDeleteView(StaffRequiredMixin, DeleteView):
    model = Branch
    template_name = 'ratings/branch_confirm_delete.html'
    success_url = reverse_lazy('branch-list')

    def form_valid(self, form):
        messages.success(self.request, 'Branch deleted.')
        return super().form_valid(form)


# =============================================================================
# Employee CRUD
# =============================================================================

class EmployeeListView(BranchAccessMixin, ListView):
    model = Employee
    template_name = 'ratings/employee_list.html'
    context_object_name = 'employees'

    def get_queryset(self):
        return _scoped_employee_qs(self.supervisor_branch)


class EmployeeCreateView(BranchAccessMixin, CreateView):
    """
    Staff can create an employee in any branch (branch field is editable).
    Supervisors can create an employee that is automatically assigned to their
    branch (branch field is hidden from the form).
    """
    model = Employee
    form_class = EmployeeForm
    template_name = 'ratings/employee_form.html'
    success_url = reverse_lazy('employee-list')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if self.supervisor_branch is not None:
            # Hide the branch field — it will be set in form_valid.
            del form.fields['branch']
        return form

    def form_valid(self, form):
        if self.supervisor_branch is not None:
            form.instance.branch = self.supervisor_branch
        messages.success(self.request, f'Employee "{form.instance}" added.')
        return super().form_valid(form)


class EmployeeUpdateView(BranchAccessMixin, UpdateView):
    """
    Staff can edit any employee.
    Supervisors can only edit employees in their own branch — enforced by the
    scoped queryset, which returns 404 for any other employee PK.
    """
    model = Employee
    form_class = EmployeeForm
    template_name = 'ratings/employee_form.html'
    success_url = reverse_lazy('employee-list')

    def get_queryset(self):
        return _scoped_employee_qs(self.supervisor_branch)

    def form_valid(self, form):
        messages.success(self.request, f'Employee "{form.instance}" updated.')
        return super().form_valid(form)


class EmployeeDeleteView(StaffRequiredMixin, DeleteView):
    """Deletion is admin-only."""
    model = Employee
    template_name = 'ratings/employee_confirm_delete.html'
    success_url = reverse_lazy('employee-list')

    def form_valid(self, form):
        messages.success(self.request, 'Employee removed.')
        return super().form_valid(form)


class EmployeeDetailView(BranchAccessMixin, DetailView):
    """
    Staff see any employee.
    Supervisors see only employees in their branch (scoped queryset → 404 otherwise).
    """
    model = Employee
    template_name = 'ratings/employee_detail.html'
    context_object_name = 'employee'

    def get_queryset(self):
        return _scoped_employee_qs(self.supervisor_branch)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['ratings'] = self.object.ratings.select_related('supervisor').order_by('-date')
        ctx['avg_score'] = self.object.ratings.aggregate(avg=Avg('score'))['avg']
        return ctx


# =============================================================================
# Daily bulk rating  (supervisors only)
# =============================================================================

@branch_access_required
def daily_rating(request, supervisor_branch=None):
    # Staff have no personal branch to do a bulk rating against.
    if supervisor_branch is None:
        messages.info(request, 'Daily bulk rating is for branch supervisors. Use the admin panel for manual entries.')
        return redirect('dashboard')

    today = timezone.now().date()
    employees = list(
        Employee.objects
        .filter(branch=supervisor_branch, is_active=True)
        .order_by('last_name', 'first_name')
    )

    if not employees:
        messages.warning(request, 'No active employees in your branch.')
        return redirect('dashboard')

    existing_map = {
        r.employee_id: r
        for r in Rating.objects.filter(supervisor=request.user, date=today, employee__in=employees)
    }

    if request.method == 'POST':
        forms_list = [
            (emp, DailyRatingRowForm(
                request.POST,
                instance=existing_map.get(emp.pk),
                prefix=f'emp_{emp.pk}',
            ))
            for emp in employees
        ]
        if all(f.is_valid() for _, f in forms_list):
            saved = 0
            for emp, form in forms_list:
                rating = form.save(commit=False)
                rating.employee = emp
                rating.supervisor = request.user
                rating.date = today
                rating.save()
                saved += 1
            messages.success(request, f'Ratings saved for {saved} employee(s) on {today}.')
            return redirect('dashboard')
    else:
        forms_list = [
            (emp, DailyRatingRowForm(
                instance=existing_map.get(emp.pk),
                prefix=f'emp_{emp.pk}',
            ))
            for emp in employees
        ]

    return render(request, 'ratings/daily_rating.html', {
        'forms_list': forms_list,
        'branch': supervisor_branch,
        'today': today,
        'already_rated': set(existing_map.keys()),
    })


# =============================================================================
# Single-employee rating
# =============================================================================

@branch_access_required
def rate_employee(request, pk, supervisor_branch=None):
    """
    Staff can rate any active employee.
    Supervisors can only rate employees in their own branch; a PK outside
    that branch returns 404.
    """
    qs = _scoped_employee_qs(supervisor_branch)
    employee = get_object_or_404(qs, pk=pk)

    today = timezone.now().date()
    existing = Rating.objects.filter(employee=employee, supervisor=request.user, date=today).first()

    if request.method == 'POST':
        form = RatingForm(request.POST, instance=existing)
        if form.is_valid():
            rating = form.save(commit=False)
            rating.employee = employee
            rating.supervisor = request.user
            rating.save()
            messages.success(request, f'Rating saved for {employee}.')
            return redirect('dashboard')
    else:
        form = RatingForm(instance=existing, initial={'date': today})

    return render(request, 'ratings/rating_form.html', {
        'form': form,
        'employee': employee,
        'existing': existing,
    })


# =============================================================================
# Reports
# =============================================================================

def _build_date_q(date_from, date_to):
    """Q object scoped to ratings__date for use inside annotations."""
    q = Q()
    if date_from:
        q &= Q(ratings__date__gte=date_from)
    if date_to:
        q &= Q(ratings__date__lte=date_to)
    return q


@branch_access_required
def employee_report(request, supervisor_branch=None):
    form = ReportFilterForm(request.GET or None)

    if supervisor_branch is not None:
        # Lock the branch dropdown to the supervisor's own branch.
        form.fields['branch'].queryset = Branch.objects.filter(pk=supervisor_branch.pk)

    employees = Employee.objects.none()
    applied = False

    if form.is_valid():
        applied = True
        date_from = form.cleaned_data.get('date_from')
        date_to   = form.cleaned_data.get('date_to')
        branch    = form.cleaned_data.get('branch')
        date_q    = _build_date_q(date_from, date_to)

        # Base queryset already respects the supervisor's branch scope.
        employees = (
            _scoped_employee_qs(supervisor_branch)
            .annotate(
                avg_score=Avg('ratings__score', filter=date_q),
                total_ratings=Count('ratings', filter=date_q),
                late_count=Count('ratings', filter=date_q & Q(ratings__late=True)),
                absent_count=Count('ratings', filter=date_q & Q(ratings__absent=True)),
                good_performance_count=Count('ratings', filter=date_q & Q(ratings__good_performance=True)),
                complaint_count=Count('ratings', filter=date_q & Q(ratings__complaint=True)),
            )
            .order_by('branch__name', 'last_name', 'first_name')
        )

        # Staff can additionally filter by a specific branch.
        if supervisor_branch is None and branch:
            employees = employees.filter(branch=branch)

    return render(request, 'ratings/reports/employee_report.html', {
        'form': form,
        'employees': employees,
        'applied': applied,
    })


@branch_access_required
def branch_report(request, supervisor_branch=None):
    form = ReportFilterForm(request.GET or None)

    if supervisor_branch is not None:
        form.fields['branch'].queryset = Branch.objects.filter(pk=supervisor_branch.pk)

    branch_rows = []
    applied = False

    if form.is_valid():
        applied = True
        date_from = form.cleaned_data.get('date_from')
        date_to   = form.cleaned_data.get('date_to')
        branch    = form.cleaned_data.get('branch')

        branch_date_q = Q()
        if date_from:
            branch_date_q &= Q(employees__ratings__date__gte=date_from)
        if date_to:
            branch_date_q &= Q(employees__ratings__date__lte=date_to)
        emp_date_q = _build_date_q(date_from, date_to)

        branches_qs = (
            Branch.objects
            .select_related('supervisor')
            .annotate(
                avg_score=Avg(
                    'employees__ratings__score',
                    filter=branch_date_q & Q(employees__is_active=True),
                ),
                total_ratings=Count(
                    'employees__ratings',
                    filter=branch_date_q & Q(employees__is_active=True),
                    distinct=True,
                ),
                active_employee_count=Count(
                    'employees',
                    filter=Q(employees__is_active=True),
                    distinct=True,
                ),
            )
            .order_by('name')
        )

        # Scope: supervisors see only their branch; staff can filter optionally.
        if supervisor_branch is not None:
            branches_qs = branches_qs.filter(pk=supervisor_branch.pk)
        elif branch:
            branches_qs = branches_qs.filter(pk=branch.pk)

        for b in branches_qs:
            rated_emps = (
                Employee.objects
                .filter(branch=b, is_active=True)
                .annotate(avg_score=Avg('ratings__score', filter=emp_date_q))
                .filter(avg_score__isnull=False)
                .order_by('-avg_score')
            )
            count = rated_emps.count()
            branch_rows.append({
                'branch': b,
                'top_employee': rated_emps.first(),
                'lowest_employee': rated_emps.last() if count > 1 else None,
            })

    return render(request, 'ratings/reports/branch_report.html', {
        'form': form,
        'branch_rows': branch_rows,
        'applied': applied,
    })


# =============================================================================
# Supervisor management  (staff only)
# =============================================================================

@login_required
def supervisor_list(request):
    """Admin-only: list all supervisors with their avg score and a Rate button."""
    if not request.user.is_staff:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    today = timezone.now().date()
    supervisors = (
        User.objects
        .filter(supervised_branch__isnull=False)
        .select_related('supervised_branch')
        .annotate(
            avg_score=Avg('received_supervisor_ratings__score'),
            total_ratings=Count('received_supervisor_ratings'),
        )
        .order_by('last_name', 'first_name', 'username')
    )
    rated_today = set(
        SupervisorRating.objects
        .filter(rated_by=request.user, date=today)
        .values_list('supervisor_id', flat=True)
    )
    return render(request, 'ratings/supervisor_list.html', {
        'supervisors': supervisors,
        'rated_today': rated_today,
        'today': today,
    })


@login_required
def rate_supervisor(request, pk):
    """Admin-only: submit or update today's rating for a supervisor."""
    if not request.user.is_staff:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    supervisor = get_object_or_404(User, pk=pk, supervised_branch__isnull=False)
    today = timezone.now().date()
    existing = SupervisorRating.objects.filter(
        supervisor=supervisor, rated_by=request.user, date=today
    ).first()

    if request.method == 'POST':
        form = SupervisorRatingForm(request.POST, instance=existing)
        if form.is_valid():
            rating = form.save(commit=False)
            rating.supervisor = supervisor
            rating.rated_by = request.user
            rating.save()
            messages.success(request, f'Rating saved for {supervisor.get_full_name() or supervisor.username}.')
            return redirect('supervisor-list')
    else:
        form = SupervisorRatingForm(instance=existing, initial={'date': today})

    return render(request, 'ratings/supervisor_rating_form.html', {
        'form': form,
        'supervisor': supervisor,
        'existing': existing,
    })


@login_required
def create_user(request):
    """Admin-only: create a supervisor (or admin) account in one step."""
    if not request.user.is_staff:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    if request.method == 'POST':
        form = SupervisorCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            branch = form.cleaned_data.get('branch')
            detail = f' and assigned to branch "{branch}"' if branch else ''
            messages.success(request, f'Account "{user.username}" created{detail}.')
            return redirect('user-list')
    else:
        form = SupervisorCreationForm()

    return render(request, 'ratings/user_create.html', {'form': form})


@login_required
def user_list(request):
    """Admin-only: list all user accounts."""
    if not request.user.is_staff:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    users = (
        User.objects
        .select_related('supervised_branch')
        .order_by('last_name', 'first_name', 'username')
    )
    return render(request, 'ratings/user_list.html', {'users': users})


# =============================================================================
# Database population  (staff only)
# =============================================================================

@login_required
def populate_db_view(request):
    if not request.user.is_staff:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    if request.method == 'POST':
        clear   = request.POST.get('clear') == '1'
        days    = int(request.POST.get('days', 30))
        out     = StringIO()

        call_command(
            'populate_db',
            clear=clear,
            days=days,
            stdout=out,
            stderr=out,
        )

        output = out.getvalue()
        messages.success(request, 'Database populated successfully.')
        return render(request, 'ratings/populate_db.html', {
            'output': output,
            'done': True,
        })

    return render(request, 'ratings/populate_db.html', {'done': False})
