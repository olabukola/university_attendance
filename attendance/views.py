
from django.db import IntegrityError, transaction
import base64
from io import BytesIO

import qrcode

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.urls import reverse
from django.utils import timezone

from academics.models import CourseRegistration
from .forms import AttendanceSessionForm
from .models import AttendanceSession, AttendanceRecord


@login_required
def create_attendance_session(request):

    if request.user.role not in ['ADMIN', 'LECTURER']:
        messages.error(
            request,
            "You are not authorised to create attendance sessions."
        )
        return redirect('/admin/')

    if request.method == 'POST':
        form = AttendanceSessionForm(
            request.POST,
            user=request.user
        )

        if form.is_valid():
            attendance_session = form.save(commit=False)
            attendance_session.created_by = request.user
            attendance_session.save()

            messages.success(
                request,
                "Attendance session created successfully."
            )

            return redirect('attendance_session_list')

    else:
        form = AttendanceSessionForm(user=request.user)

    return render(
        request,
        'attendance/create_session.html',
        {'form': form}
    )


@login_required
def attendance_session_list(request):

    if request.user.role == 'LECTURER':
        sessions = AttendanceSession.objects.filter(
            created_by=request.user
        )

    elif request.user.role == 'ADMIN':
        sessions = AttendanceSession.objects.all()

    else:
        messages.error(
            request,
            "You are not authorised to view this page."
        )
        return redirect('/admin/')

    return render(
        request,
        'attendance/session_list.html',
        {'sessions': sessions}
    )


@login_required
def toggle_attendance_session(request, session_id):

    if request.method != 'POST':
        return redirect('attendance_session_list')

    session = get_object_or_404(
        AttendanceSession,
        id=session_id
    )

    if request.user.role == 'LECTURER':
        if session.created_by != request.user:
            messages.error(
                request,
                "You cannot manage this session."
            )
            return redirect('attendance_session_list')

    elif request.user.role != 'ADMIN':
        messages.error(request, "You are not authorised.")
        return redirect('/admin/')

    session.is_open = not session.is_open
    session.save(update_fields=['is_open'])

    if session.is_open:
        messages.success(request, "Attendance session opened.")
    else:
        messages.success(request, "Attendance session closed.")

    return redirect('attendance_session_list')


@login_required
def attendance_session_qr(request, session_id):

    session = get_object_or_404(
        AttendanceSession,
        id=session_id
    )

    if request.user.role == 'LECTURER':
        if session.created_by != request.user:
            messages.error(
                request,
                "You cannot access this QR code."
            )
            return redirect('attendance_session_list')

    elif request.user.role != 'ADMIN':
        messages.error(request, "You are not authorised.")
        return redirect('/admin/')

    attendance_url = request.build_absolute_uri(
        reverse(
            'mark_attendance',
            kwargs={'token': session.qr_token}
        )
    )

    qr = qrcode.make(attendance_url)

    buffer = BytesIO()
    qr.save(buffer, format='PNG')

    qr_image = base64.b64encode(
        buffer.getvalue()
    ).decode('utf-8')

    return render(
        request,
        'attendance/session_qr.html',
        {
            'session': session,
            'qr_image': qr_image,
            'attendance_url': attendance_url,
        }
    )


@login_required
def mark_attendance(request, token):

    session = get_object_or_404(
        AttendanceSession,
        qr_token=token
    )

    # Only students can mark attendance
    if request.user.role != 'STUDENT':
        messages.error(
            request,
            "Only students can mark attendance."
        )
        return redirect('login')

    # Check student profile
    try:
        student = request.user.student_profile
    except Exception:
        return render(
            request,
            'attendance/attendance_result.html',
            {
                'message': 'Your student profile is not configured.',
                'success': False
            }
        )

    now = timezone.localtime(timezone.now())

    # Check whether attendance is open
    if not session.is_open:
        message = 'Attendance is currently closed.'

    # Check QR expiration
    elif session.qr_expires_at and now > timezone.localtime(session.qr_expires_at):
        message = 'This QR code has expired.'

    # Check scheduled session date
    elif now.date() != session.session_date:
        message = 'Attendance is only available on the scheduled session date.'

    # Check session start and end time
    elif now < timezone.localtime(session.start_time):
        message = 'Attendance has not started yet.'

    elif now > timezone.localtime(session.end_time):
        message = 'The attendance session has ended.'

    # Check course registration
    elif not CourseRegistration.objects.filter(
        student=student,
        course_offering=session.course_offering
    ).exists():
        message = 'You are not registered for this course.'

    else:
        message = None

    if message:
        return render(
            request,
            'attendance/attendance_result.html',
            {
                'message': message,
                'success': False
            }
        )

    # Display confirmation page
    if request.method == 'GET':
        return render(
            request,
            'attendance/confirm_attendance.html',
            {'session': session}
        )

    # Record attendance
    if request.method == 'POST':

        try:
            with transaction.atomic():

                AttendanceRecord.objects.create(
                    attendance_session=session,
                    student=student,
                    status=AttendanceRecord.Status.PRESENT,
                    method=AttendanceRecord.Method.QR_CODE,
                    marked_by=request.user
                )

            return render(
                request,
                'attendance/attendance_result.html',
                {
                    'message': 'Your attendance has been recorded successfully.',
                    'success': True
                }
            )

        except IntegrityError:

            return render(
                request,
                'attendance/attendance_result.html',
                {
                    'message': 'Your attendance has already been recorded.',
                    'success': False
                }
            )

    return redirect('dashboard')
