
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from accounts.models import User, StudentProfile, LecturerProfile
from academics.models import (
    Faculty,
    Department,
    AcademicSession,
    Semester,
    Course,
    CourseOffering,
    CourseRegistration,
)
from attendance.models import AttendanceSession, AttendanceRecord


def login_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':

        email = request.POST.get('email', '').strip()
        password = request.POST.get('password')

        user = authenticate(
            request,
            email=email,
            password=password
        )

        if user is not None:

            login(request, user)

            return redirect('dashboard')

        messages.error(
            request,
            'Invalid email address or password.'
        )

    return render(request, 'accounts/login.html')


@login_required
def dashboard(request):

    role = request.user.role

    if role == 'LECTURER':
        return render(
            request,
            'accounts/lecturer_dashboard.html'
        )

    elif role == 'STUDENT':
        return render(
            request,
            'accounts/student_dashboard.html'
        )

    elif role == 'ADMIN':

        context = {
            # User statistics
            'total_users': User.objects.count(),
            'total_students': StudentProfile.objects.count(),
            'total_lecturers': LecturerProfile.objects.count(),
            'total_admins': User.objects.filter(
                role='ADMIN'
            ).count(),

            # Academic statistics
            'total_faculties': Faculty.objects.count(),
            'total_departments': Department.objects.count(),
            'total_sessions': AcademicSession.objects.count(),
            'total_semesters': Semester.objects.count(),
            'total_courses': Course.objects.count(),
            'total_course_offerings': CourseOffering.objects.count(),
            'total_registrations': CourseRegistration.objects.count(),

            # Attendance statistics
            'total_attendance_sessions': AttendanceSession.objects.count(),
            'open_attendance_sessions': AttendanceSession.objects.filter(
                is_open=True
            ).count(),
            'total_attendance_records': AttendanceRecord.objects.count(),
            'present_records': AttendanceRecord.objects.filter(
                status='PRESENT'
            ).count(),
            'late_records': AttendanceRecord.objects.filter(
                status='LATE'
            ).count(),

            # Current academic session
            'current_session': AcademicSession.objects.filter(
                is_current=True
            ).first(),

            # Recent attendance sessions
            'recent_sessions': AttendanceSession.objects.select_related(
                'course_offering__course',
                'course_offering__lecturer__user'
            ).order_by('-created_at')[:5],
        }

        return render(
            request,
            'accounts/admin_dashboard.html',
            context
        )

    messages.error(request, 'Your account role is not recognised.')
    logout(request)

    return redirect('login')


@login_required
def logout_view(request):

    logout(request)

    messages.success(
        request,
        'You have logged out successfully.'
    )

    return redirect('login')
