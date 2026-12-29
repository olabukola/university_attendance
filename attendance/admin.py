
from django.contrib import admin
from .models import AttendanceSession, AttendanceRecord


@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):

    list_display = (
        'title',
        'course_offering',
        'session_date',
        'start_time',
        'end_time',
        'is_open',
        'created_by',
    )

    list_filter = (
        'is_open',
        'session_date',
        'course_offering__academic_session',
    )

    search_fields = (
        'title',
        'course_offering__course__code',
        'course_offering__course__title',
    )

    readonly_fields = (
        'qr_token',
        'created_at',
    )


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):

    list_display = (
        'student',
        'attendance_session',
        'status',
        'method',
        'marked_at',
        'marked_by',
    )

    list_filter = (
        'status',
        'method',
        'attendance_session__session_date',
    )

    search_fields = (
        'student__matric_number',
        'student__user__email',
        'attendance_session__title',
    )

    readonly_fields = ('marked_at',)
