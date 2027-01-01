
import base64
from io import BytesIO

import qrcode

from django.db import IntegrityError, transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.urls import reverse
from django.utils import timezone

from academics.models import CourseRegistration
from .forms import AttendanceSessionForm
from .models import AttendanceSession, AttendanceRecord


def is_admin(user):
    return user.role == 'ADMIN'


def is_lecturer(user):
    return user.role == 'LECTURER'


def can_manage_session(user, session):
    if is_admin(user):
        return True

    if is_lecturer(user):
        return (
            session.created_by_id == user.id
            and session.course_offering.lecturer.user_id == user.id
        )

    return False


@login_required
def create_attendance_session(request):

    if request.user.role not in ['ADMIN', 'LECTURER']:
        messages.error(
            request,
            'You are not authorised to create attendance sessions.'
        )
        return redirect('dashboard')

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
                'Attendance session created successfully.'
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

    if is_lecturer(request.user):
        sessions = AttendanceSession.objects.filter(
            created_by=request.user
        )

    elif is_admin(request.user):
        sessions = AttendanceSession.objects.all()

    else:
        messages.error(
            request,
            'You are not authorised to view attendance sessions.'
        )
        return redirect('dashboard')

    sessions = sessions.select_related(
        'course_offering__course',
        'course_offering__academic_session',
        'course_offering__lecturer',
        'created_by'
    ).order_by('-created_at')

    return render(
        request,
        'attendance/session_list.html',
        {'sessions': sessions}
    )


@login_required
def toggle_attendance_session(request, session_id):

    if request.method != 'POST':
        messages.error(
            request,
            'Invalid request method.'
        )
        return redirect('attendance_session_list')

    if request.user.role not in ['ADMIN', 'LECTURER']:
        messages.error(
            request,
            'You are not authorised.'
        )
        return redirect('dashboard')

    session = get_object_or_404(
        AttendanceSession.objects.select_related(
            'course_offering__lecturer'
        ),
        id=session_id
    )

    if not can_manage_session(request.user, session):
        messages.error(
            request,
            'You are not authorised to manage this session.'
        )
        return redirect('attendance_session_list')

    if session.session_status != AttendanceSession.Status.SCHEDULED:
        messages.error(
            request,
            'Completed or cancelled sessions cannot be reopened.'
        )
        return redirect('attendance_session_list')

    session.is_open = not session.is_open

    session.save(update_fields=['is_open'])

    if session.is_open:
        messages.success(
            request,
            'Attendance session opened.'
        )
    else:
        messages.success(
            request,
            'Attendance session closed. Please confirm its outcome.'
        )

    return redirect('attendance_session_list')


@login_required
def update_attendance_session_status(request, session_id):

    if request.method != 'POST':
        messages.error(
            request,
            'Invalid request method.'
        )
        return redirect('attendance_session_list')

    if request.user.role not in ['ADMIN', 'LECTURER']:
        messages.error(
            request,
            'You are not authorised.'
        )
        return redirect('dashboard')

    session = get_object_or_404(
        AttendanceSession.objects.select_related(
            'course_offering__lecturer'
        ),
        id=session_id
    )

    if not can_manage_session(request.user, session):
        messages.error(
            request,
            'You are not authorised to update this session.'
        )
        return redirect('attendance_session_list')

    if session.session_status != AttendanceSession.Status.SCHEDULED:
        messages.error(
            request,
            'This session outcome has already been confirmed.'
        )
        return redirect('attendance_session_list')

    if session.is_open:
        messages.error(
            request,
            'Close attendance before confirming the session outcome.'
        )
        return redirect('attendance_session_list')

    new_status = request.POST.get('session_status')

    if new_status not in [
        AttendanceSession.Status.COMPLETED,
        AttendanceSession.Status.CANCELLED
    ]:
        messages.error(
            request,
            'Invalid session outcome.'
        )
        return redirect('attendance_session_list')

    session.session_status = new_status

    session.save(update_fields=['session_status'])

    if new_status == AttendanceSession.Status.COMPLETED:
        messages.success(
            request,
            'Attendance session marked as completed.'
        )
    else:
        messages.success(
            request,
            'Attendance session marked as cancelled.'
        )

    return redirect('attendance_session_list')


@login_required
def attendance_session_qr(request, session_id):

    if request.user.role not in ['ADMIN', 'LECTURER']:
        messages.error(
            request,
            'You are not authorised to access attendance QR codes.'
        )
        return redirect('dashboard')

    session = get_object_or_404(
        AttendanceSession.objects.select_related(
            'course_offering__lecturer'
        ),
        id=session_id
    )

    if not can_manage_session(request.user, session):
        messages.error(
            request,
            'You are not authorised to access this QR code.'
        )
        return redirect('attendance_session_list')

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
        AttendanceSession.objects.select_related(
            'course_offering__course'
        ),
        qr_token=token
    )

    if request.user.role != 'STUDENT':
        messages.error(
            request,
            'Only students can mark attendance.'
        )
        return redirect('login')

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

    if request.method not in ['GET', 'POST']:
        return redirect('dashboard')

    now = timezone.localtime(timezone.now())

    if session.session_status != AttendanceSession.Status.SCHEDULED:
        message = 'This attendance session has been completed or cancelled.'

    elif not session.is_open:
        message = 'Attendance is currently closed.'

    elif (
        session.qr_expires_at
        and now > timezone.localtime(session.qr_expires_at)
    ):
        message = 'This QR code has expired.'

    elif now.date() != session.session_date:
        message = (
            'Attendance is only available on the scheduled session date.'
        )

    elif now < timezone.localtime(session.start_time):
        message = 'Attendance has not started yet.'

    elif not CourseRegistration.objects.filter(
        student=student,
        course_offering=session.course_offering,
        is_active=True
    ).exists():
        message = 'You are not actively registered for this course.'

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

    # Determine attendance status using the scheduled end time.
    if now <= timezone.localtime(session.end_time):
        attendance_status = AttendanceRecord.Status.PRESENT
    else:
        attendance_status = AttendanceRecord.Status.LATE

    if request.method == 'GET':
        return render(
            request,
            'attendance/confirm_attendance.html',
            {
                'session': session,
                'attendance_status': attendance_status
            }
        )

    if request.method == 'POST':

        try:
            with transaction.atomic():

                AttendanceRecord.objects.create(
                    attendance_session=session,
                    student=student,
                    status=attendance_status,
                    method=AttendanceRecord.Method.QR_CODE,
                    marked_by=request.user
                )

            if attendance_status == AttendanceRecord.Status.LATE:
                success_message = (
                    'Your attendance has been recorded successfully as LATE.'
                )
            else:
                success_message = (
                    'Your attendance has been recorded successfully.'
                )

            return render(
                request,
                'attendance/attendance_result.html',
                {
                    'message': success_message,
                    'success': True
                }
            )

        except IntegrityError:
            return render(
                request,
                'attendance/attendance_result.html',
                {
                    'message': (
                        'Your attendance has already been recorded.'
                    ),
                    'success': False
                }
            )

    return redirect('dashboard')
