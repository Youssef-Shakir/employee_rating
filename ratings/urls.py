from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),

    # Branch
    path('branches/', views.BranchListView.as_view(), name='branch-list'),
    path('branches/new/', views.BranchCreateView.as_view(), name='branch-create'),
    path('branches/<int:pk>/edit/', views.BranchUpdateView.as_view(), name='branch-update'),
    path('branches/<int:pk>/delete/', views.BranchDeleteView.as_view(), name='branch-delete'),

    # Employee
    path('employees/', views.EmployeeListView.as_view(), name='employee-list'),
    path('employees/new/', views.EmployeeCreateView.as_view(), name='employee-create'),
    path('employees/<int:pk>/', views.EmployeeDetailView.as_view(), name='employee-detail'),
    path('employees/<int:pk>/edit/', views.EmployeeUpdateView.as_view(), name='employee-update'),
    path('employees/<int:pk>/delete/', views.EmployeeDeleteView.as_view(), name='employee-delete'),

    # Rating
    path('rate/daily/', views.daily_rating, name='daily-rating'),
    path('employees/<int:pk>/rate/', views.rate_employee, name='rate-employee'),

    # Reports
    path('reports/employees/', views.employee_report, name='report-employees'),
    path('reports/branches/', views.branch_report, name='report-branches'),

    # Supervisor management (admin only)
    path('supervisors/', views.supervisor_list, name='supervisor-list'),
    path('supervisors/<int:pk>/rate/', views.rate_supervisor, name='rate-supervisor'),

    # User / account management (admin only)
    path('users/', views.user_list, name='user-list'),
    path('users/new/', views.create_user, name='user-create'),

    # Database population (admin only)
    path('populate/', views.populate_db_view, name='populate-db'),
]
