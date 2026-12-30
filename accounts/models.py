
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from academics.models import Department


class UserManager(BaseUserManager):

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email address is required")

        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', 'ADMIN')

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):

    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrator'
        LECTURER = 'LECTURER', 'Lecturer'
        STUDENT = 'STUDENT', 'Student'

    username = None

    email = models.EmailField(unique=True)

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT
    )

    phone_number = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    must_change_password = models.BooleanField(
        default=False
    )

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return f"{self.email} ({self.role})"


class StudentProfile(models.Model):

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile'
    )

    matric_number = models.CharField(max_length=30, unique=True)

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='students'
    )

    level = models.PositiveIntegerField(
        choices=[
            (100, '100 Level'),
            (200, '200 Level'),
            (300, '300 Level'),
            (400, '400 Level'),
            (500, '500 Level'),
            (600, '600 Level'),
        ]
    )

    def __str__(self):
        return f"{self.matric_number} - {self.user.get_full_name()}"


class LecturerProfile(models.Model):

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='lecturer_profile'
    )

    staff_id = models.CharField(max_length=30, unique=True)

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='lecturers'
    )

    def __str__(self):
        return f"{self.staff_id} - {self.user.get_full_name()}"
