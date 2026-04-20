"""
Management command: populate_db

Creates a realistic sample dataset:
  - 1 admin superuser
  - 5 branches, each with a supervisor account
  - 6–8 employees per branch
  - 30 days of employee ratings
  - 30 days of supervisor ratings (admin → supervisors)

Usage:
    python manage.py populate_db           # add data (skip if already exists)
    python manage.py populate_db --clear   # wipe ratings data first, then repopulate
"""

import random
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from ratings.models import Branch, Employee, Rating, SupervisorRating


# ── Static sample data ────────────────────────────────────────────────────────

BRANCHES = [
    ('Downtown',    'Cairo, Downtown St.'),
    ('Northside',   'Alexandria, North Corniche'),
    ('Westgate',    'Giza, 6th of October'),
    ('East Campus', 'Cairo, Nasr City'),
    ('Central Hub', 'Cairo, Heliopolis'),
]

SUPERVISORS = [
    ('sara_jones',   'Sara',   'Jones',   'sara@example.com'),
    ('mike_hassan',  'Mike',   'Hassan',  'mike@example.com'),
    ('lena_omar',    'Lena',   'Omar',    'lena@example.com'),
    ('james_karim',  'James',  'Karim',   'james@example.com'),
    ('nora_fahmy',   'Nora',   'Fahmy',   'nora@example.com'),
]

FIRST_NAMES = [
    'Ahmed', 'Fatima', 'Mohamed', 'Yasmin', 'Omar', 'Nadia',
    'Hassan', 'Dina', 'Khaled', 'Rania', 'Tarek', 'Hana',
    'Youssef', 'Mariam', 'Samer', 'Layla', 'Adel', 'Sara',
    'Ibrahim', 'Nour', 'Walid', 'Eman', 'Bassem', 'Heba',
]

LAST_NAMES = [
    'Ali', 'Mohamed', 'Hassan', 'Ibrahim', 'Mahmoud', 'Ahmed',
    'El-Sayed', 'Abdallah', 'Mostafa', 'Saleh', 'Khalil', 'Farouk',
    'Mansour', 'Nasser', 'Zaki', 'Ramadan', 'Osman', 'Sobhi',
]

POSITIONS = [
    'Cashier', 'Sales Associate', 'Team Lead', 'Stock Clerk',
    'Customer Service', 'Shift Supervisor', 'Accountant', 'Driver',
]


def _random_date_in_last_n_days(n: int) -> date:
    return date.today() - timedelta(days=random.randint(0, n - 1))


class Command(BaseCommand):
    help = 'Populate the database with sample branches, employees and ratings.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Delete all existing rating data before populating.',
        )
        parser.add_argument(
            '--days',
            type=int,
            default=30,
            help='Number of past days to generate ratings for (default: 30).',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        random.seed(42)

        if options['clear']:
            self.stdout.write('Clearing existing data...')
            SupervisorRating.objects.all().delete()
            Rating.objects.all().delete()
            Employee.objects.all().delete()
            Branch.objects.all().delete()
            User.objects.filter(is_superuser=False).delete()
            self.stdout.write(self.style.WARNING('  Cleared.'))

        days = options['days']

        # ── Admin ─────────────────────────────────────────────────────────────
        admin, created = User.objects.get_or_create(
            username='admin',
            defaults=dict(email='admin@example.com', is_staff=True, is_superuser=True),
        )
        if created:
            admin.set_password('admin123')
            admin.save()
            self.stdout.write(self.style.SUCCESS('  Created superuser: admin / admin123'))
        else:
            self.stdout.write('  Superuser "admin" already exists, skipping.')

        # ── Branches + supervisors ─────────────────────────────────────────────
        branches = []
        for (branch_name, location), (username, first, last, email) in zip(BRANCHES, SUPERVISORS):
            supervisor, _ = User.objects.get_or_create(
                username=username,
                defaults=dict(first_name=first, last_name=last, email=email),
            )
            supervisor.set_password('pass1234')
            supervisor.save()

            branch, _ = Branch.objects.get_or_create(
                name=branch_name,
                defaults=dict(location=location, supervisor=supervisor),
            )
            # Make sure supervisor is linked even if branch already existed
            if branch.supervisor != supervisor:
                branch.supervisor = supervisor
                branch.save()

            branches.append(branch)

        self.stdout.write(f'  {len(branches)} branches ready.')

        # ── Employees ─────────────────────────────────────────────────────────
        employees_created = 0
        all_employees: list[Employee] = []
        used_emails: set[str] = set(
            Employee.objects.values_list('email', flat=True)
        )

        for branch in branches:
            count = random.randint(6, 8)
            for _ in range(count):
                first = random.choice(FIRST_NAMES)
                last  = random.choice(LAST_NAMES)
                base  = f'{first.lower()}.{last.lower()}'
                email = f'{base}@example.com'
                # avoid collisions
                suffix = 1
                while email in used_emails:
                    email = f'{base}{suffix}@example.com'
                    suffix += 1
                used_emails.add(email)

                emp, created = Employee.objects.get_or_create(
                    email=email,
                    defaults=dict(
                        first_name=first,
                        last_name=last,
                        branch=branch,
                        position=random.choice(POSITIONS),
                        hired_date=_random_date_in_last_n_days(365 * 3),
                        is_active=True,
                    ),
                )
                all_employees.append(emp)
                if created:
                    employees_created += 1

        self.stdout.write(f'  {employees_created} employees created.')

        # ── Employee ratings ───────────────────────────────────────────────────
        ratings_created = 0
        for emp in all_employees:
            supervisor = emp.branch.supervisor
            if not supervisor:
                continue
            for delta in range(days):
                day = date.today() - timedelta(days=delta)
                # ~80 % chance of a rating on any given day
                if random.random() > 0.80:
                    continue
                score = random.choices(
                    [1, 2, 3, 4, 5],
                    weights=[5, 10, 20, 40, 25],
                )[0]
                _, created = Rating.objects.get_or_create(
                    employee=emp,
                    supervisor=supervisor,
                    date=day,
                    defaults=dict(
                        score=score,
                        late=random.random() < 0.12,
                        absent=random.random() < 0.06,
                        good_performance=score >= 4 and random.random() < 0.5,
                        complaint=score <= 2 and random.random() < 0.4,
                        notes='',
                    ),
                )
                if created:
                    ratings_created += 1

        self.stdout.write(f'  {ratings_created} employee ratings created.')

        # ── Supervisor ratings ─────────────────────────────────────────────────
        sup_ratings_created = 0
        for branch in branches:
            supervisor = branch.supervisor
            if not supervisor:
                continue
            for delta in range(days):
                day = date.today() - timedelta(days=delta)
                if random.random() > 0.75:
                    continue
                score = random.choices(
                    [1, 2, 3, 4, 5],
                    weights=[3, 8, 20, 42, 27],
                )[0]
                _, created = SupervisorRating.objects.get_or_create(
                    supervisor=supervisor,
                    rated_by=admin,
                    date=day,
                    defaults=dict(score=score, notes=''),
                )
                if created:
                    sup_ratings_created += 1

        self.stdout.write(f'  {sup_ratings_created} supervisor ratings created.')

        self.stdout.write(self.style.SUCCESS('\nDatabase populated successfully!'))
        self.stdout.write('')
        self.stdout.write('  Admin login:      admin / admin123')
        self.stdout.write('  Supervisor login: sara_jones / pass1234  (and others)')
