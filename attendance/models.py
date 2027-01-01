
import uuid

from django.db import models
from django.conf import settings

from academics.models import CourseOffering
from accounts.models import StudentProfile


class AttendanceSession(models.Model):

    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.PROTECT,
        related_name='attendance_sessions'
    )

    title = models.CharField(max_length=150)

    session_date = models.DateField()

    start_time = models.DateTimeField()

    end_time = models.DateTimeField()

    is_open = models.BooleanField(default=False)

    session_status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.SCHEDULED
    )

    qr_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    qr_expires_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_attendance_sessions'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-session_date', '-created_at']

    def __str__(self):
        return f"{self.course_offering.course.code} - {self.title}"


class AttendanceRecord(models.Model):

    class Status(models.TextChoices):
        PRESENT = 'PRESENT', 'Present'
        LATE = 'LATE', 'Late'

    class Method(models.TextChoices):
        QR_CODE = 'QR_CODE', 'QR Code'
        MANUAL = 'MANUAL', 'Manual'

    attendance_session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.PROTECT,
        related_name='records'
    )

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='attendance_records'
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PRESENT
    )

    method = models.CharField(
        max_length=10,
        choices=Method.choices
    )

    marked_at = models.DateTimeField(auto_now_add=True)

    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='marked_attendance_records'
    )

    class Meta:
        ordering = ['-marked_at']

        constraints = [
            models.UniqueConstraint(
                fields=['attendance_session', 'student'],
                name='unique_student_attendance_per_session'
            )
        ]

    def __str__(self):
        return f"{self.student.matric_number} - {self.status}"
