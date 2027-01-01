
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q, Prefetch
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import StudentProfile

from .models import (
    Course,
    Faculty,
    Department,
    Semester,
    AcademicSession,
    CourseOffering,
    CourseRegistration,
    CourseRegistrationHistory,
)


@login_required
def course_pool(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to access Course Pool Management.'
        )
        return redirect('dashboard')

    courses = Course.objects.select_related(
        'department',
        'department__faculty',
        'semester'
    ).order_by(
        'department__faculty__name',
        'department__name',
        'level',
        'code'
    )

    search = request.GET.get('search', '').strip()
    faculty_id = request.GET.get('faculty', '')
    department_id = request.GET.get('department', '')
    level = request.GET.get('level', '')
    semester_id = request.GET.get('semester', '')

    if search:
        courses = courses.filter(
            Q(code__icontains=search) |
            Q(title__icontains=search)
        )

    if faculty_id:
        courses = courses.filter(department__faculty_id=faculty_id)

    if department_id:
        courses = courses.filter(department_id=department_id)

    if level:
        courses = courses.filter(level=level)

    if semester_id:
        courses = courses.filter(semester_id=semester_id)

    context = {
        'courses': courses,
        'total_courses': courses.count(),
        'faculties': Faculty.objects.all().order_by('name'),
        'departments': Department.objects.select_related(
            'faculty'
        ).order_by('name'),
        'semesters': Semester.objects.all().order_by('name'),
        'selected_faculty': faculty_id,
        'selected_department': department_id,
        'selected_level': level,
        'selected_semester': semester_id,
        'search': search,
    }

    return render(request, 'academics/course_pool.html', context)


@login_required
def add_course(request):

    if request.user.role != 'ADMIN':
        messages.error(request, 'You are not authorised to add courses.')
        return redirect('dashboard')

    faculties = Faculty.objects.all().order_by('name')
    departments = Department.objects.select_related('faculty').order_by('name')
    semesters = Semester.objects.all().order_by('name')

    if request.method == 'POST':

        faculty_id = request.POST.get('faculty')
        department_id = request.POST.get('department')
        code = request.POST.get('code', '').strip().upper()
        title = request.POST.get('title', '').strip()
        level = request.POST.get('level')
        semester_id = request.POST.get('semester')

        if not all([
            faculty_id, department_id, code,
            title, level, semester_id
        ]):
            messages.error(request, 'Please complete all course fields.')

        elif Course.objects.filter(code__iexact=code).exists():
            messages.error(request, 'This course code already exists.')

        else:
            try:
                department = Department.objects.get(
                    id=department_id,
                    faculty_id=faculty_id
                )

                semester = Semester.objects.get(id=semester_id)
                level = int(level)

                if level not in [100, 200, 300, 400, 500, 600]:
                    raise ValueError

                with transaction.atomic():
                    Course.objects.create(
                        department=department,
                        code=code,
                        title=title,
                        level=level,
                        semester=semester
                    )

                messages.success(
                    request,
                    f'Course {code} - {title} added successfully.'
                )
                return redirect('course_pool')

            except (Department.DoesNotExist, Semester.DoesNotExist):
                messages.error(
                    request,
                    'Invalid faculty, department or semester selection.'
                )

            except ValueError:
                messages.error(
                    request,
                    'Please select a valid course level.'
                )

            except IntegrityError:
                messages.error(
                    request,
                    'The course could not be saved. Check for duplicate course codes.'
                )

    context = {
        'faculties': faculties,
        'departments': departments,
        'semesters': semesters,
    }

    return render(request, 'academics/add_course.html', context)


@login_required
def course_registration_management(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to access Course Registration Management.'
        )
        return redirect('dashboard')

    total_students = StudentProfile.objects.count()

    total_registrations = CourseRegistration.objects.filter(
        is_active=True
    ).count()

    total_offerings = CourseOffering.objects.filter(
        is_active=True
    ).count()

    current_session = AcademicSession.objects.filter(
        is_current=True
    ).first()

    recent_registrations = CourseRegistration.objects.filter(
        is_active=True
    ).select_related(
        'student',
        'student__user',
        'student__department',
        'course_offering',
        'course_offering__course',
        'course_offering__academic_session',
        'course_offering__lecturer',
        'course_offering__lecturer__user'
    ).order_by('-registered_at')[:10]

    context = {
        'total_students': total_students,
        'total_registrations': total_registrations,
        'total_offerings': total_offerings,
        'current_session': current_session,
        'recent_registrations': recent_registrations,
    }

    return render(
        request,
        'academics/course_registration_management.html',
        context
    )


@login_required
def individual_course_registration(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to register students for courses.'
        )
        return redirect('dashboard')

    students = StudentProfile.objects.select_related(
        'user',
        'department',
        'department__faculty'
    ).order_by('matric_number')

    sessions = AcademicSession.objects.all().order_by('-name')
    semesters = Semester.objects.all().order_by('name')

    offerings = CourseOffering.objects.filter(
        is_active=True
    ).select_related(
        'course',
        'course__department',
        'course__department__faculty',
        'course__semester',
        'academic_session',
        'lecturer',
        'lecturer__user'
    ).order_by('course__code')

    if request.method == 'POST':

        student_id = request.POST.get('student')
        session_id = request.POST.get('academic_session')
        semester_id = request.POST.get('semester')
        offering_ids = request.POST.getlist('offerings')

        try:
            student = StudentProfile.objects.get(id=student_id)
            academic_session = AcademicSession.objects.get(id=session_id)
            semester = Semester.objects.get(id=semester_id)

            if not offering_ids:
                raise ValueError('Please select at least one course.')

            selected_offerings = list(
                CourseOffering.objects.filter(
                    id__in=offering_ids,
                    academic_session=academic_session,
                    course__semester=semester,
                    is_active=True
                ).select_related('course')
            )

            if len(selected_offerings) != len(set(offering_ids)):
                raise ValueError(
                    'One or more selected course offerings are invalid.'
                )

            new_registrations = []
            new_history_records = []

            reactivated_count = 0
            already_active_count = 0

            with transaction.atomic():

                existing_records = (
                    CourseRegistration.objects
                    .select_for_update()
                    .filter(
                        student=student,
                        course_offering__in=selected_offerings
                    )
                )

                existing_map = {
                    record.course_offering_id: record
                    for record in existing_records
                }

                now = timezone.now()

                for offering in selected_offerings:

                    existing_record = existing_map.get(offering.id)

                    if existing_record:

                        if existing_record.is_active:
                            already_active_count += 1

                        else:
                            existing_record.is_active = True
                            existing_record.deregistered_at = None
                            existing_record.deregistered_by = None
                            existing_record.deregistration_reason = ''

                            existing_record.save(
                                update_fields=[
                                    'is_active',
                                    'deregistered_at',
                                    'deregistered_by',
                                    'deregistration_reason'
                                ]
                            )

                            new_history_records.append(
                                CourseRegistrationHistory(
                                    registration=existing_record,
                                    started_at=now
                                )
                            )

                            reactivated_count += 1

                    else:
                        new_registrations.append(
                            CourseRegistration(
                                student=student,
                                course_offering=offering
                            )
                        )

                if new_registrations:
                    CourseRegistration.objects.bulk_create(
                        new_registrations
                    )

                    for registration in new_registrations:
                        new_history_records.append(
                            CourseRegistrationHistory(
                                registration=registration,
                                started_at=registration.registered_at
                            )
                        )

                if new_history_records:
                    CourseRegistrationHistory.objects.bulk_create(
                        new_history_records
                    )

            total_registered = len(new_registrations) + reactivated_count

            if total_registered:
                messages.success(
                    request,
                    f'{total_registered} course registration(s) completed '
                    f'for {student.matric_number}. '
                    f'{len(new_registrations)} new registration(s) and '
                    f'{reactivated_count} reactivation(s).'
                )

            if already_active_count:
                messages.warning(
                    request,
                    f'{already_active_count} course registration(s) '
                    f'were already active.'
                )

            return redirect('course_registration_management')

        except (
            StudentProfile.DoesNotExist,
            AcademicSession.DoesNotExist,
            Semester.DoesNotExist,
            TypeError,
            ValueError
        ) as error:

            messages.error(
                request,
                str(error) if isinstance(error, ValueError)
                else 'Invalid student, academic session or semester selection.'
            )

        except IntegrityError:
            messages.error(
                request,
                'Registration could not be completed because of a database conflict.'
            )

    context = {
        'students': students,
        'sessions': sessions,
        'semesters': semesters,
        'offerings': offerings,
    }

    return render(
        request,
        'academics/individual_course_registration.html',
        context
    )


@login_required
def course_deregistration(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to manage course deregistration.'
        )
        return redirect('dashboard')

    sessions = AcademicSession.objects.all().order_by('-name')

    registrations = CourseRegistration.objects.filter(
        is_active=True
    ).select_related(
        'student',
        'student__user',
        'student__department',
        'course_offering',
        'course_offering__course',
        'course_offering__academic_session'
    ).order_by(
        'student__matric_number',
        'course_offering__course__code'
    )

    search = request.GET.get('search', '').strip()
    session_id = request.GET.get('academic_session', '')

    if search:
        registrations = registrations.filter(
            Q(student__matric_number__icontains=search) |
            Q(student__user__first_name__icontains=search) |
            Q(student__user__last_name__icontains=search) |
            Q(student__user__email__icontains=search)
        )

    if session_id:
        registrations = registrations.filter(
            course_offering__academic_session_id=session_id
        )

    if request.method == 'POST':

        registration_id = request.POST.get('registration_id')
        reason = request.POST.get('reason', '').strip()
        confirmation = request.POST.get('confirm_deregistration')

        if confirmation != 'YES':
            messages.error(request, 'Please confirm the deregistration action.')

        elif not reason:
            messages.error(request, 'Please provide a reason for deregistration.')

        else:
            try:
                with transaction.atomic():

                    registration = (
                        CourseRegistration.objects
                        .select_for_update()
                        .select_related(
                            'student',
                            'course_offering__course'
                        )
                        .get(
                            id=registration_id,
                            is_active=True
                        )
                    )

                    now = timezone.now()

                    history_record = (
                        CourseRegistrationHistory.objects
                        .select_for_update()
                        .filter(
                            registration=registration,
                            ended_at__isnull=True
                        )
                        .order_by('-started_at')
                        .first()
                    )

                    if not history_record:
                        raise ValueError(
                            'No active registration history was found. '
                            'Deregistration was not completed.'
                        )

                    history_record.ended_at = now
                    history_record.ended_by = request.user
                    history_record.end_reason = reason

                    history_record.save(
                        update_fields=[
                            'ended_at',
                            'ended_by',
                            'end_reason'
                        ]
                    )

                    registration.is_active = False
                    registration.deregistered_at = now
                    registration.deregistered_by = request.user
                    registration.deregistration_reason = reason

                    registration.save(
                        update_fields=[
                            'is_active',
                            'deregistered_at',
                            'deregistered_by',
                            'deregistration_reason'
                        ]
                    )

                messages.success(
                    request,
                    f'{registration.student.matric_number} has been '
                    f'deregistered from '
                    f'{registration.course_offering.course.code} successfully.'
                )

            except CourseRegistration.DoesNotExist:
                messages.error(
                    request,
                    'The selected registration was not found or is already deregistered.'
                )

            except ValueError as error:
                messages.error(request, str(error))

            except (TypeError, IntegrityError):
                messages.error(
                    request,
                    'Deregistration could not be completed. Please try again.'
                )

        return redirect('course_deregistration')

    context = {
        'registrations': registrations,
        'sessions': sessions,
        'search': search,
        'selected_session': session_id,
        'total_active_registrations': registrations.count(),
    }

    return render(
        request,
        'academics/course_deregistration.html',
        context
    )


@login_required
def edit_course(request, course_id):

    if request.user.role != 'ADMIN':
        messages.error(request, 'You are not authorised to edit courses.')
        return redirect('dashboard')

    course = get_object_or_404(Course, id=course_id)

    faculties = Faculty.objects.all().order_by('name')
    departments = Department.objects.select_related('faculty').order_by('name')
    semesters = Semester.objects.all().order_by('name')

    if request.method == 'POST':

        faculty_id = request.POST.get('faculty')
        department_id = request.POST.get('department')
        code = request.POST.get('code', '').strip().upper()
        title = request.POST.get('title', '').strip()
        level = request.POST.get('level')
        semester_id = request.POST.get('semester')

        if not all([
            faculty_id, department_id, code,
            title, level, semester_id
        ]):
            messages.error(request, 'Please complete all course fields.')

        elif Course.objects.filter(
            code__iexact=code
        ).exclude(id=course.id).exists():
            messages.error(request, 'This course code already exists.')

        else:
            try:
                department = Department.objects.get(
                    id=department_id,
                    faculty_id=faculty_id
                )

                semester = Semester.objects.get(id=semester_id)
                level = int(level)

                if level not in [100, 200, 300, 400, 500, 600]:
                    raise ValueError

                with transaction.atomic():
                    course.department = department
                    course.code = code
                    course.title = title
                    course.level = level
                    course.semester = semester
                    course.save()

                messages.success(
                    request,
                    f'{course.code} updated successfully.'
                )
                return redirect('course_pool')

            except (Department.DoesNotExist, Semester.DoesNotExist):
                messages.error(
                    request,
                    'Invalid faculty, department or semester selection.'
                )

            except ValueError:
                messages.error(
                    request,
                    'Please select a valid course level.'
                )

            except IntegrityError:
                messages.error(
                    request,
                    'The course could not be updated. Check for duplicate codes.'
                )

    context = {
        'course': course,
        'faculties': faculties,
        'departments': departments,
        'semesters': semesters,
        'is_edit': True,
    }

    return render(request, 'academics/add_course.html', context)


@login_required
def delete_course(request, course_id):

    if request.user.role != 'ADMIN':
        messages.error(request, 'You are not authorised to delete courses.')
        return redirect('dashboard')

    if request.method != 'POST':
        return redirect('course_pool')

    try:
        with transaction.atomic():

            course = Course.objects.select_for_update().get(id=course_id)

            if CourseOffering.objects.filter(course=course).exists():
                messages.error(
                    request,
                    f'{course.code} cannot be deleted because it has '
                    'already been allocated to a lecturer. '
                    'Preserve its allocation and registration history.'
                )

            else:
                course_code = course.code
                course.delete()

                messages.success(
                    request,
                    f'{course_code} deleted successfully.'
                )

    except Course.DoesNotExist:
        messages.error(request, 'The selected course was not found.')

    except IntegrityError:
        messages.error(
            request,
            'This course cannot be deleted because it is being used '
            'by another record.'
        )

    return redirect('course_pool')


@login_required
def course_registration_report(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to access Course Registration Reports.'
        )
        return redirect('dashboard')

    registrations = CourseRegistration.objects.select_related(
        'student',
        'student__user',
        'student__department',
        'student__department__faculty',
        'course_offering',
        'course_offering__course',
        'course_offering__course__department',
        'course_offering__course__semester',
        'course_offering__academic_session',
        'course_offering__lecturer',
        'course_offering__lecturer__user',
        'deregistered_by'
    ).prefetch_related(
        Prefetch(
            'history',
            queryset=CourseRegistrationHistory.objects.select_related(
                'ended_by'
            ).order_by('-started_at')
        )
    ).order_by(
        'student__matric_number',
        'course_offering__course__code'
    )

    search = request.GET.get('search', '').strip()
    session_id = request.GET.get('academic_session', '')
    faculty_id = request.GET.get('faculty', '')
    department_id = request.GET.get('department', '')
    level = request.GET.get('level', '')
    semester_id = request.GET.get('semester', '')
    status = request.GET.get('status', '')

    if search:
        registrations = registrations.filter(
            Q(student__matric_number__icontains=search) |
            Q(student__user__first_name__icontains=search) |
            Q(student__user__last_name__icontains=search) |
            Q(student__user__email__icontains=search) |
            Q(course_offering__course__code__icontains=search) |
            Q(course_offering__course__title__icontains=search)
        )

    if session_id:
        registrations = registrations.filter(
            course_offering__academic_session_id=session_id
        )

    if faculty_id:
        registrations = registrations.filter(
            student__department__faculty_id=faculty_id
        )

    if department_id:
        registrations = registrations.filter(
            student__department_id=department_id
        )

    if level:
        registrations = registrations.filter(student__level=level)

    if semester_id:
        registrations = registrations.filter(
            course_offering__course__semester_id=semester_id
        )

    if status == 'active':
        registrations = registrations.filter(is_active=True)

    elif status == 'deregistered':
        registrations = registrations.filter(is_active=False)

    context = {
        'registrations': registrations,
        'total_registrations': registrations.count(),
        'active_registrations': registrations.filter(
            is_active=True
        ).count(),
        'deregistered_registrations': registrations.filter(
            is_active=False
        ).count(),
        'sessions': AcademicSession.objects.all().order_by('-name'),
        'faculties': Faculty.objects.all().order_by('name'),
        'departments': Department.objects.select_related(
            'faculty'
        ).order_by('name'),
        'semesters': Semester.objects.all().order_by('name'),
        'search': search,
        'selected_session': session_id,
        'selected_faculty': faculty_id,
        'selected_department': department_id,
        'selected_level': level,
        'selected_semester': semester_id,
        'selected_status': status,
    }

    return render(
        request,
        'academics/course_registration_report.html',
        context
    )

@login_required
def production_academic_diagnostic(request):

    if request.user.role != 'ADMIN' or not request.user.is_superuser:
        messages.error(
            request,
            'You are not authorised to access this diagnostic page.'
        )
        return redirect('dashboard')

    faculties = Faculty.objects.all().order_by('name')

    departments = Department.objects.select_related(
        'faculty'
    ).order_by(
        'faculty__name',
        'name'
    )

    context = {
        'faculties': faculties,
        'departments': departments,
        'total_faculties': faculties.count(),
        'total_departments': departments.count(),
    }

    return render(
        request,
        'academics/production_academic_diagnostic.html',
        context
    )

@login_required
def production_academic_diagnostic(request):

    if request.user.role != 'ADMIN' or not request.user.is_superuser:
        messages.error(
            request,
            'You are not authorised to access this diagnostic page.'
        )
        return redirect('dashboard')

    faculties = Faculty.objects.all().order_by('name')

    departments = Department.objects.select_related(
        'faculty'
    ).order_by(
        'faculty__name',
        'name'
    )

    context = {
        'faculties': faculties,
        'departments': departments,
        'total_faculties': faculties.count(),
        'total_departments': departments.count(),
    }

    return render(
        request,
        'academics/production_academic_diagnostic.html',
        context
    )
