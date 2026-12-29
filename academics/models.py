from django.db import models


class Faculty(models.Model):
    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.name


class Department(models.Model):
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.CASCADE,
        related_name='departments'
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.name


class AcademicSession(models.Model):
    name = models.CharField(max_length=20, unique=True)
    is_current = models.BooleanField(default=False)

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
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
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

    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['course', 'academic_session'],
                name='unique_course_offering_per_session'
            )
        ]

    def __str__(self):
        return f"{self.course.code} - {self.academic_session.name}"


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
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'course_offering'],
                name='unique_student_course_registration'
            )
        ]

    def __str__(self):
        return f"{self.student.matric_number} - {self.course_offering.course.code}"
