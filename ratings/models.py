from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator


class Branch(models.Model):
    name = models.CharField(max_length=100, unique=True)
    location = models.CharField(max_length=200, blank=True)
    supervisor = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='supervised_branch',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'branches'
        ordering = ['name']

    def __str__(self):
        return self.name


class Employee(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='employees')
    position = models.CharField(max_length=100, blank=True)
    hired_date = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return f'{self.first_name} {self.last_name}'

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'


class Rating(models.Model):
    SCORE_CHOICES = [(i, str(i)) for i in range(1, 6)]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='ratings')
    supervisor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='submitted_ratings')
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text='Score from 1 (poor) to 5 (excellent)',
    )
    late = models.BooleanField(default=False)
    absent = models.BooleanField(default=False)
    good_performance = models.BooleanField(default=False)
    complaint = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']
        unique_together = ('employee', 'supervisor', 'date')

    def __str__(self):
        return f'{self.employee} — {self.score}/5 on {self.date}'


class SupervisorRating(models.Model):
    """Admin rates a supervisor — one rating per admin per supervisor per day."""
    SCORE_CHOICES = [(i, str(i)) for i in range(1, 6)]

    supervisor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='received_supervisor_ratings',
    )
    rated_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='given_supervisor_ratings',
    )
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text='Score from 1 (poor) to 5 (excellent)',
    )
    notes = models.TextField(blank=True)
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']
        unique_together = ('supervisor', 'rated_by', 'date')
        verbose_name = 'supervisor rating'

    def __str__(self):
        name = self.supervisor.get_full_name() or self.supervisor.username
        return f'{name} — {self.score}/5 on {self.date}'
