
from django.contrib import admin
from .models import (
    Faculty,
    Department,
    AcademicSession,
    Semester,
    Course,
    CourseOffering,
    CourseRegistration,
)


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')
    search_fields = ('name', 'code')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'faculty')
    list_filter = ('faculty',)
    search_fields = ('name', 'code')


@admin.register(AcademicSession)
class AcademicSessionAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_current')
    list_filter = ('is_current',)


@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ('name',)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = (
        'code',
        'title',
        'department',
        'level',
        'semester',
    )
    list_filter = ('department', 'level', 'semester')
    search_fields = ('code', 'title')


@admin.register(CourseOffering)
class CourseOfferingAdmin(admin.ModelAdmin):
    list_display = (
        'course',
        'academic_session',
        'lecturer',
        'is_active',
    )
    list_filter = ('academic_session', 'is_active')
    search_fields = (
        'course__code',
        'course__title',
        'lecturer__staff_id',
    )


@admin.register(CourseRegistration)
class CourseRegistrationAdmin(admin.ModelAdmin):
    list_display = (
        'student',
        'course_offering',
        'registered_at',
    )
    list_filter = (
        'course_offering__academic_session',
    )
    search_fields = (
        'student__matric_number',
        'course_offering__course__code',
    )
