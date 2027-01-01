
from django.db.models import Q
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash

import secrets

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


# =====================================================
# LOGIN
# =====================================================

def login_view(request):

    if request.user.is_authenticated:

        if request.user.must_change_password:
            return redirect('force_password_change')

        return redirect('dashboard')

    if request.method == 'POST':

        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password')

        user = authenticate(
            request,
            email=email,
            password=password
        )

        if user is not None:

            login(request, user)

            if user.must_change_password:
                return redirect('force_password_change')

            return redirect('dashboard')

        messages.error(
            request,
            'Invalid email address or password.'
        )

    return render(request, 'accounts/login.html')


# =====================================================
# MANDATORY PASSWORD CHANGE
# =====================================================

@login_required
def force_password_change(request):

    if not request.user.must_change_password:
        return redirect('dashboard')

    if request.method == 'POST':

        form = PasswordChangeForm(
            user=request.user,
            data=request.POST
        )

        if form.is_valid():

            user = form.save()

            user.must_change_password = False
            user.save(update_fields=['must_change_password'])

            update_session_auth_hash(request, user)

            messages.success(
                request,
                'Your password has been changed successfully.'
            )

            return redirect('dashboard')

    else:
        form = PasswordChangeForm(user=request.user)

    return render(
        request,
        'accounts/change_password.html',
        {'form': form}
    )


# =====================================================
# DASHBOARD
# =====================================================

@login_required
def dashboard(request):

    if request.user.must_change_password:
        return redirect('force_password_change')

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
            'total_users': User.objects.count(),
            'total_students': StudentProfile.objects.count(),
            'total_lecturers': LecturerProfile.objects.count(),

            'total_admins': User.objects.filter(
                role='ADMIN'
            ).count(),

            'total_faculties': Faculty.objects.count(),
            'total_departments': Department.objects.count(),
            'total_sessions': AcademicSession.objects.count(),
            'total_semesters': Semester.objects.count(),
            'total_courses': Course.objects.count(),
            'total_course_offerings': CourseOffering.objects.count(),
            'total_registrations': CourseRegistration.objects.count(),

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

            'current_session': AcademicSession.objects.filter(
                is_current=True
            ).first(),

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

    messages.error(
        request,
        'Your account role is not recognised.'
    )

    logout(request)

    return redirect('login')


# =====================================================
# STUDENT MANAGEMENT
# =====================================================

@login_required
def student_management(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to access this page.'
        )
        return redirect('dashboard')

    faculty_id = request.GET.get('faculty', '').strip()
    department_id = request.GET.get('department', '').strip()
    level = request.GET.get('level', '').strip()
    search = request.GET.get('search', '').strip()

    students = StudentProfile.objects.select_related(
        'user',
        'department',
        'department__faculty'
    ).all().order_by('matric_number')

    faculties = Faculty.objects.all().order_by('name')
    departments = Department.objects.all().order_by('name')

    if faculty_id:

        try:
            selected_faculty = Faculty.objects.filter(
                id=int(faculty_id)
            ).first()
        except (ValueError, TypeError):
            selected_faculty = None

        if selected_faculty:

            students = students.filter(
                department__faculty=selected_faculty
            )

            departments = departments.filter(
                faculty=selected_faculty
            )

        else:
            faculty_id = ''

    if department_id:

        try:
            selected_department = departments.filter(
                id=int(department_id)
            ).first()
        except (ValueError, TypeError):
            selected_department = None

        if selected_department:
            students = students.filter(
                department=selected_department
            )
        else:
            department_id = ''

    valid_levels = [100, 200, 300, 400, 500, 600]

    if level:

        try:
            level_value = int(level)

            if level_value in valid_levels:
                students = students.filter(level=level_value)
            else:
                level = ''

        except ValueError:
            level = ''

    if search:
        students = students.filter(
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(matric_number__icontains=search) |
            Q(user__email__icontains=search)
        )

    context = {
        'students': students,
        'faculties': faculties,
        'departments': departments,
        'selected_faculty': faculty_id,
        'selected_department': department_id,
        'selected_level': level,
        'search_query': search,
        'total_students': StudentProfile.objects.count(),
        'filtered_students_count': students.count(),
    }

    return render(
        request,
        'accounts/student_management.html',
        context
    )


# =====================================================
# ADD NEW STUDENT - INDIVIDUAL REGISTRATION
# =====================================================

@login_required
def add_student(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to add students.'
        )
        return redirect('dashboard')

    faculties = Faculty.objects.all().order_by('name')

    departments = Department.objects.select_related(
        'faculty'
    ).all().order_by('name')

    levels = [100, 200, 300, 400, 500, 600]

    context = {
        'faculties': faculties,
        'departments': departments,
        'levels': levels,
        'form_data': {},
    }

    if request.method == 'POST':

        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        phone_number = request.POST.get('phone_number', '').strip()
        matric_number = request.POST.get('matric_number', '').strip()
        faculty_id = request.POST.get('faculty', '').strip()
        department_id = request.POST.get('department', '').strip()
        level = request.POST.get('level', '').strip()

        context['form_data'] = {
            'first_name': first_name,
            'last_name': last_name,
            'email': email,
            'phone_number': phone_number,
            'matric_number': matric_number,
            'faculty': faculty_id,
            'department': department_id,
            'level': level,
        }

        errors = []

        if not all([
            first_name,
            last_name,
            email,
            matric_number,
            faculty_id,
            department_id,
            level,
        ]):
            errors.append(
                'Please complete all required fields.'
            )

        if User.objects.filter(email__iexact=email).exists():
            errors.append(
                'This email address is already registered.'
            )

        if StudentProfile.objects.filter(
            matric_number__iexact=matric_number
        ).exists():
            errors.append(
                'This matriculation number already exists.'
            )

        faculty = Faculty.objects.filter(
            id=faculty_id
        ).first()

        department = Department.objects.filter(
            id=department_id,
            faculty=faculty
        ).first() if faculty else None

        if not faculty:
            errors.append('Please select a valid faculty.')

        if not department:
            errors.append(
                'Please select a department belonging to the selected faculty.'
            )

        try:
            level_value = int(level)

            if level_value not in levels:
                raise ValueError

        except (ValueError, TypeError):
            errors.append(
                'Please select a valid academic level.'
            )
            level_value = None

        if errors:

            for error in errors:
                messages.error(request, error)

            return render(
                request,
                'accounts/add_student.html',
                context
            )

        try:

            temporary_password = secrets.token_urlsafe(12)

            with transaction.atomic():

                user = User.objects.create_user(
                    email=email,
                    password=temporary_password,
                    first_name=first_name,
                    last_name=last_name,
                    phone_number=phone_number,
                    role='STUDENT',
                    must_change_password=True,
                    is_active=True,
                )

                StudentProfile.objects.create(
                    user=user,
                    matric_number=matric_number,
                    department=department,
                    level=level_value,
                )

            context.update({
                'created_student': True,
                'student_credentials': {
                    'name': f'{first_name} {last_name}',
                    'email': email,
                    'matric_number': matric_number,
                    'temporary_password': temporary_password,
                },
            })

            messages.success(
                request,
                'Student account created successfully.'
            )

            return render(
                request,
                'accounts/add_student.html',
                context
            )

        except Exception:
            messages.error(
                request,
                'The student could not be created. Please check the details and try again.'
            )

    return render(
        request,
        'accounts/add_student.html',
        context
    )


# =====================================================
# EDIT STUDENT
# =====================================================

@login_required
def edit_student(request, student_id):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to edit students.'
        )
        return redirect('dashboard')

    student = get_object_or_404(
        StudentProfile.objects.select_related(
            'user',
            'department',
            'department__faculty'
        ),
        id=student_id
    )

    faculties = Faculty.objects.all().order_by('name')

    departments = Department.objects.select_related(
        'faculty'
    ).all().order_by('name')

    levels = [100, 200, 300, 400, 500, 600]

    if request.method == 'POST':

        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        phone_number = request.POST.get('phone_number', '').strip()
        matric_number = request.POST.get('matric_number', '').strip()
        faculty_id = request.POST.get('faculty', '').strip()
        department_id = request.POST.get('department', '').strip()
        level = request.POST.get('level', '').strip()

        errors = []

        if not all([
            first_name,
            last_name,
            email,
            matric_number,
            faculty_id,
            department_id,
            level,
        ]):
            errors.append('Please complete all required fields.')

        if User.objects.filter(
            email__iexact=email
        ).exclude(id=student.user_id).exists():
            errors.append('This email address is already registered.')

        if StudentProfile.objects.filter(
            matric_number__iexact=matric_number
        ).exclude(id=student.id).exists():
            errors.append('This matriculation number already exists.')

        faculty = Faculty.objects.filter(
            id=faculty_id
        ).first()

        department = Department.objects.filter(
            id=department_id,
            faculty=faculty
        ).first() if faculty else None

        if not department:
            errors.append(
                'Please select a valid department belonging to the selected faculty.'
            )

        try:
            level_value = int(level)

            if level_value not in levels:
                raise ValueError

        except (ValueError, TypeError):
            errors.append('Please select a valid academic level.')
            level_value = None

        if errors:

            for error in errors:
                messages.error(request, error)

        else:

            with transaction.atomic():

                student.user.first_name = first_name
                student.user.last_name = last_name
                student.user.email = email
                student.user.phone_number = phone_number
                student.user.save()

                student.matric_number = matric_number
                student.department = department
                student.level = level_value
                student.save()

            messages.success(
                request,
                'Student information updated successfully.'
            )

            return redirect('student_management')

    context = {
        'student': student,
        'faculties': faculties,
        'departments': departments,
        'levels': levels,
    }

    return render(
        request,
        'accounts/edit_student.html',
        context
    )


# =====================================================
# ADD NEW LECTURER
# =====================================================

@login_required
def add_lecturer(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to add lecturers.'
        )
        return redirect('dashboard')

    faculties = Faculty.objects.all().order_by('name')

    departments = Department.objects.select_related(
        'faculty'
    ).all().order_by('name')

    context = {
        'faculties': faculties,
        'departments': departments,
    }

    if request.method == 'POST':

        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        phone_number = request.POST.get('phone_number', '').strip()
        staff_id = request.POST.get('staff_id', '').strip()
        faculty_id = request.POST.get('faculty', '').strip()
        department_id = request.POST.get('department', '').strip()

        errors = []

        if not all([
            first_name,
            last_name,
            email,
            staff_id,
            faculty_id,
            department_id,
        ]):
            errors.append('Please complete all required fields.')

        if User.objects.filter(email__iexact=email).exists():
            errors.append('This email address is already registered.')

        if LecturerProfile.objects.filter(
            staff_id__iexact=staff_id
        ).exists():
            errors.append('This staff ID already exists.')

        faculty = Faculty.objects.filter(id=faculty_id).first()

        department = Department.objects.filter(
            id=department_id,
            faculty=faculty
        ).first() if faculty else None

        if not department:
            errors.append(
                'Please select a valid department belonging to the selected faculty.'
            )

        if errors:

            for error in errors:
                messages.error(request, error)

        else:

            temporary_password = secrets.token_urlsafe(12)

            try:

                with transaction.atomic():

                    user = User.objects.create_user(
                        email=email,
                        password=temporary_password,
                        first_name=first_name,
                        last_name=last_name,
                        phone_number=phone_number,
                        role='LECTURER',
                        must_change_password=True,
                        is_active=True,
                    )

                    LecturerProfile.objects.create(
                        user=user,
                        staff_id=staff_id,
                        department=department,
                    )

                context['created_lecturer'] = True

                context['lecturer_credentials'] = {
                    'name': f'{first_name} {last_name}',
                    'email': email,
                    'staff_id': staff_id,
                    'temporary_password': temporary_password,
                }

                messages.success(
                    request,
                    'Lecturer account created successfully.'
                )

                return render(
                    request,
                    'accounts/add_lecturer.html',
                    context
                )

            except Exception:
                messages.error(
                    request,
                    'The lecturer could not be created. Please check the details and try again.'
                )

    return render(
        request,
        'accounts/add_lecturer.html',
        context
    )


# =====================================================
# LECTURER MANAGEMENT
# =====================================================

@login_required
def lecturer_management(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to access this page.'
        )
        return redirect('dashboard')

    search = request.GET.get('search', '').strip()
    faculty_id = request.GET.get('faculty', '').strip()
    department_id = request.GET.get('department', '').strip()

    lecturers = LecturerProfile.objects.select_related(
        'user',
        'department',
        'department__faculty'
    ).all().order_by('staff_id')

    faculties = Faculty.objects.all().order_by('name')
    departments = Department.objects.all().order_by('name')

    if faculty_id:

        try:
            faculty = Faculty.objects.filter(
                id=int(faculty_id)
            ).first()
        except (ValueError, TypeError):
            faculty = None

        if faculty:

            lecturers = lecturers.filter(
                department__faculty=faculty
            )

            departments = departments.filter(
                faculty=faculty
            )

        else:
            faculty_id = ''

    if department_id:

        try:
            department = departments.filter(
                id=int(department_id)
            ).first()
        except (ValueError, TypeError):
            department = None

        if department:
            lecturers = lecturers.filter(
                department=department
            )
        else:
            department_id = ''

    if search:

        lecturers = lecturers.filter(
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__email__icontains=search) |
            Q(staff_id__icontains=search)
        )

    context = {
        'lecturers': lecturers,
        'faculties': faculties,
        'departments': departments,
        'search_query': search,
        'selected_faculty': faculty_id,
        'selected_department': department_id,
        'total_lecturers': LecturerProfile.objects.count(),
        'filtered_lecturers_count': lecturers.count(),
    }

    return render(
        request,
        'accounts/lecturer_management.html',
        context
    )


# =====================================================
# LOGOUT
# =====================================================

@login_required
def logout_view(request):

    logout(request)

    messages.success(
        request,
        'You have logged out successfully.'
    )

    return redirect('login')
