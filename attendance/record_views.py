from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.db import models

from .models import AttendanceRecord


@login_required
def attendance_records(request):

    if request.user.role not in ['ADMIN', 'LECTURER']:
        messages.error(
            request,
            'You are not authorised to view attendance records.'
        )
        return redirect('dashboard')

    if request.user.role == 'ADMIN':
        records = AttendanceRecord.objects.all()

    else:
        records = AttendanceRecord.objects.filter(
            attendance_session__course_offering__lecturer__user=request.user
        )

    records = records.select_related(
        'attendance_session',
        'attendance_session__course_offering',
        'attendance_session__course_offering__course',
        'attendance_session__course_offering__academic_session',
        'student',
        'student__user',
        'student__department'
    ).order_by(
        '-attendance_session__session_date',
        '-marked_at'
    )

    search = request.GET.get('search', '').strip()

    if search:
        records = records.filter(
            models.Q(student__matric_number__icontains=search) |
            models.Q(student__user__first_name__icontains=search) |
            models.Q(student__user__last_name__icontains=search) |
            models.Q(attendance_session__course_offering__course__code__icontains=search) |
            models.Q(attendance_session__course_offering__course__title__icontains=search)
        )

    context = {
        'records': records,
        'search': search,
        'total_records': records.count(),
        'page_title': 'Attendance Records',
    }

    return render(
        request,
        'attendance/attendance_records.html',
        context
    )
