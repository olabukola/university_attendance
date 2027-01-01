
from django.db import models


class Faculty(models.Model):
    name = models.CharField(
        max_length=150,
        unique=True
    )

    code = models.CharField(
        max_length=20,
        unique=True
    )

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.code})"


class Department(models.Model):
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.CASCADE,
        related_name='departments'
    )

    name = models.CharField(
        max_length=150
    )

    code = models.CharField(
        max_length=20,
        unique=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['faculty', 'name'],
                name='unique_department_name_per_faculty'
            )
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.name} ({self.code}) - "
            f"{self.faculty.code}"
        )


class AcademicSession(models.Model):
    name = models.CharField(
        max_length=20,
        unique=True
    )

    is_current = models.BooleanField(
        default=False
    )

    def __str__(self):
        return self.name


class Semester(models.Model):

    class SemesterType(models.TextChoices):
        FIRST = 'FIRST', 'First Semester'
        SECOND = 'SECOND', 'Second Semester'

    name = models.CharField(
        max_length=10,
        choices=SemesterType.choices
    )

    def __str__(self):
        return self.get_name_display()


class Course(models.Model):
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='courses'
    )

    code = models.CharField(
        max_length=20,
        unique=True
    )

    title = models.CharField(
        max_length=200
    )

    level = models.PositiveIntegerField()

    semester = models.ForeignKey(
        Semester,
        on_delete=models.PROTECT
    )

    def __str__(self):
        return f"{self.code} - {self.title}"


class CourseOffering(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name='offerings'
    )

    academic_session = models.ForeignKey(
        AcademicSession,
        on_delete=models.PROTECT,
        related_name='course_offerings'
    )

    lecturer = models.ForeignKey(
        'accounts.LecturerProfile',
        on_delete=models.PROTECT,
        related_name='course_offerings'
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['course', 'academic_session'],
                name='unique_course_offering_per_session'
            )
        ]

    def __str__(self):
        return (
            f"{self.course.code} - "
            f"{self.academic_session.name}"
        )


class CourseRegistration(models.Model):
    student = models.ForeignKey(
        'accounts.StudentProfile',
        on_delete=models.PROTECT,
        related_name='course_registrations'
    )

    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.PROTECT,
        related_name='registrations'
    )

    registered_at = models.DateTimeField(
        auto_now_add=True
    )

    is_active = models.BooleanField(
        default=True
    )

    deregistered_at = models.DateTimeField(
        null=True,
        blank=True
    )

    deregistered_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='course_deregistrations'
    )

    deregistration_reason = models.TextField(
        blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'course_offering'],
                name='unique_student_course_registration'
            )
        ]

    def __str__(self):
        status = 'Active' if self.is_active else 'Deregistered'

        return (
            f"{self.student.matric_number} - "
            f"{self.course_offering.course.code} ({status})"
        )


class CourseRegistrationHistory(models.Model):

    registration = models.ForeignKey(
        CourseRegistration,
        on_delete=models.PROTECT,
        related_name='history'
    )

    started_at = models.DateTimeField()

    ended_at = models.DateTimeField(
        null=True,
        blank=True
    )

    ended_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='course_registration_history_ended'
    )

    end_reason = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ['-started_at']

        indexes = [
            models.Index(
                fields=['registration', 'started_at'],
                name='reg_history_start_idx'
            )
        ]

    def __str__(self):
        return (
            f"{self.registration.student.matric_number} - "
            f"{self.registration.course_offering.course.code} - "
            f"{self.started_at}"
        )
