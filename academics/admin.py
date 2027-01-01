
from django.contrib import admin

from .models import (
    Faculty,
    Department,
    AcademicSession,
    Semester,
    Course,
    CourseOffering,
    CourseRegistration,
    CourseRegistrationHistory,
)


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'code',
        'department_count',
    )

    search_fields = (
        'name',
        'code',
    )

    ordering = ('name',)

    def department_count(self, obj):
        return obj.departments.count()

    department_count.short_description = 'Total Departments'


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'code',
        'faculty',
        'faculty_code',
    )

    list_filter = (
        'faculty',
    )

    search_fields = (
        'name',
        'code',
        'faculty__name',
        'faculty__code',
    )

    ordering = (
        'faculty__name',
        'name',
    )

    autocomplete_fields = (
        'faculty',
    )

    def faculty_code(self, obj):
        return obj.faculty.code

    faculty_code.short_description = 'Faculty Code'


@admin.register(AcademicSession)
class AcademicSessionAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'is_current',
    )

    list_filter = (
        'is_current',
    )

    search_fields = ('name',)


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

    list_filter = (
        'department__faculty',
        'department',
        'level',
        'semester',
    )

    search_fields = (
        'code',
        'title',
        'department__name',
        'department__code',
    )


@admin.register(CourseOffering)
class CourseOfferingAdmin(admin.ModelAdmin):

    list_display = (
        'course',
        'academic_session',
        'lecturer',
        'is_active',
    )

    list_filter = (
        'academic_session',
        'is_active',
    )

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
        'is_active',
        'deregistered_at',
    )

    list_filter = (
        'is_active',
        'course_offering__academic_session',
    )

    search_fields = (
        'student__matric_number',
        'course_offering__course__code',
    )

    readonly_fields = (
        'student',
        'course_offering',
        'registered_at',
        'is_active',
        'deregistered_at',
        'deregistered_by',
        'deregistration_reason',
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CourseRegistrationHistory)
class CourseRegistrationHistoryAdmin(admin.ModelAdmin):

    list_display = (
        'registration',
        'started_at',
        'ended_at',
        'ended_by',
    )

    list_filter = (
        'started_at',
        'ended_at',
    )

    search_fields = (
        'registration__student__matric_number',
        'registration__course_offering__course__code',
    )

    readonly_fields = (
        'registration',
        'started_at',
        'ended_at',
        'ended_by',
        'end_reason',
        'created_at',
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
