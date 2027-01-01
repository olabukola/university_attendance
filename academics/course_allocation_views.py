from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import render, redirect
from django.db.models import Q

from .models import Course, AcademicSession, CourseOffering
from accounts.models import LecturerProfile


@login_required
def course_allocation_management(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to manage course allocations.'
        )
        return redirect('dashboard')

    courses = Course.objects.select_related(
        'department',
        'department__faculty',
        'semester'
    ).order_by('code')

    sessions = AcademicSession.objects.all().order_by('-name')

    lecturers = LecturerProfile.objects.filter(
        user__role='LECTURER'
    ).select_related(
        'user',
        'department'
    ).order_by(
        'user__first_name',
        'user__last_name'
    )

    if request.method == 'POST':

        course_id = request.POST.get('course')
        session_id = request.POST.get('academic_session')
        lecturer_id = request.POST.get('lecturer')

        try:
            with transaction.atomic():

                course = Course.objects.get(id=course_id)

                academic_session = AcademicSession.objects.get(
                    id=session_id
                )

                lecturer = LecturerProfile.objects.get(
                    id=lecturer_id,
                    user__role='LECTURER'
                )

                offering = CourseOffering.objects.select_for_update().filter(
                    course=course,
                    academic_session=academic_session
                ).first()

                if offering:

                    if offering.lecturer_id == lecturer.id and offering.is_active:
                        messages.warning(
                            request,
                            'This course is already allocated to the selected lecturer.'
                        )

                    else:
                        offering.lecturer = lecturer
                        offering.is_active = True
                        offering.save(
                            update_fields=['lecturer', 'is_active']
                        )

                        messages.success(
                            request,
                            f'{course.code} has been allocated to '
                            f'{lecturer.user.get_full_name()} successfully.'
                        )

                else:

                    CourseOffering.objects.create(
                        course=course,
                        academic_session=academic_session,
                        lecturer=lecturer,
                        is_active=True
                    )

                    messages.success(
                        request,
                        f'{course.code} has been allocated to '
                        f'{lecturer.user.get_full_name()} successfully.'
                    )

            return redirect('course_allocation_management')

        except (
            Course.DoesNotExist,
            AcademicSession.DoesNotExist,
            LecturerProfile.DoesNotExist,
            TypeError,
            ValueError
        ):
            messages.error(
                request,
                'Invalid course, academic session or lecturer selection.'
            )

        except IntegrityError:
            messages.error(
                request,
                'The course allocation could not be completed. '
                'Please check the existing allocation.'
            )

    allocations = CourseOffering.objects.select_related(
        'course',
        'course__department',
        'course__department__faculty',
        'academic_session',
        'lecturer',
        'lecturer__user',
        'lecturer__department'
    ).order_by(
        '-academic_session__name',
        'course__code'
    )

    context = {
        'courses': courses,
        'sessions': sessions,
        'lecturers': lecturers,
        'allocations': allocations,
        'total_allocations': allocations.filter(is_active=True).count(),
    }

    return render(
        request,
        'academics/course_allocation_management.html',
        context
    )
