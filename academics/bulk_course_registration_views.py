
from io import BytesIO
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

from accounts.models import StudentProfile

from .models import (
    Faculty,
    Department,
    AcademicSession,
    CourseOffering,
    CourseRegistration,
    CourseRegistrationHistory,
)


def normalize_identifier(value):
    """
    Normalise matric numbers and course codes by removing
    whitespace and converting letters to uppercase.
    """
    if value is None:
        return ''

    return re.sub(r'\s+', '', str(value)).upper()


@login_required
def bulk_course_registration(request):

    if request.user.role != 'ADMIN':
        messages.error(
            request,
            'You are not authorised to perform bulk course registration.'
        )
        return redirect('dashboard')

    # DOWNLOAD EXCEL TEMPLATE

    if request.method == 'GET' and request.GET.get('download_template') == '1':

        workbook = Workbook()

        worksheet = workbook.active
        worksheet.title = 'Course Registrations'

        headers = [
            'Name',
            'Matric No',
            'Course Code',
        ]

        worksheet.append(headers)

        for cell in worksheet[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill(
                start_color='4A0D16',
                end_color='4A0D16',
                fill_type='solid'
            )
            cell.alignment = Alignment(horizontal='center')

        worksheet.column_dimensions['A'].width = 30
        worksheet.column_dimensions['B'].width = 25
        worksheet.column_dimensions['C'].width = 20

        instructions = workbook.create_sheet('Instructions')

        instructions.append(['EL-Amin University, Minna'])
        instructions.append(['Bulk Course Registration Excel Template'])
        instructions.append([])
        instructions.append(['Instructions'])
        instructions.append([
            '1. Enter the full name of the registered student.'
        ])
        instructions.append([
            '2. Enter the matriculation number exactly as registered.'
        ])
        instructions.append([
            '3. Enter the course code for an active course offering.'
        ])
        instructions.append([
            '4. Do not change the column headings in the first worksheet.'
        ])
        instructions.append([
            '5. Each row represents one student-course registration.'
        ])
        instructions.append([
            '6. Use one row for each course a student is registering for.'
        ])
        instructions.append([
            '7. Do not include duplicate student-course combinations.'
        ])
        instructions.append([
            '8. Select the academic session on the bulk registration page.'
        ])
        instructions.append([
            '9. Save the completed workbook in Excel (.xlsx) format.'
        ])

        instructions.column_dimensions['A'].width = 85

        instructions['A1'].font = Font(
            bold=True,
            size=16,
            color='4A0D16'
        )

        instructions['A2'].font = Font(
            bold=True,
            size=13
        )

        instructions['A4'].font = Font(
            bold=True,
            color='4A0D16'
        )

        for row in instructions.iter_rows():
            for cell in row:
                cell.alignment = Alignment(
                    vertical='center',
                    wrap_text=True
                )

        output = BytesIO()
        workbook.save(output)
        output.seek(0)

        response = HttpResponse(
            output.getvalue(),
            content_type=(
                'application/vnd.openxmlformats-officedocument.'
                'spreadsheetml.sheet'
            )
        )

        response['Content-Disposition'] = (
            'attachment; filename="EL-Amin_Bulk_Course_Registration_Template.xlsx"'
        )

        return response

    faculties = Faculty.objects.all().order_by('name')

    departments = Department.objects.select_related(
        'faculty'
    ).order_by('name')

    sessions = AcademicSession.objects.all().order_by('-name')

    students = StudentProfile.objects.select_related(
        'user',
        'department',
        'department__faculty'
    ).order_by('matric_number')

    offerings = CourseOffering.objects.filter(
        is_active=True
    ).select_related(
        'course',
        'course__department',
        'course__semester',
        'academic_session',
        'lecturer',
        'lecturer__user'
    ).order_by('course__code')

    # STUDENT FILTERS

    faculty_id = request.GET.get('faculty')
    department_id = request.GET.get('department')
    level = request.GET.get('level')

    if faculty_id:
        students = students.filter(
            department__faculty_id=faculty_id
        )

    if department_id:
        students = students.filter(
            department_id=department_id
        )

    if level:
        students = students.filter(level=level)

    # PROCESS BULK REGISTRATION

    if request.method == 'POST':

        registration_type = request.POST.get(
            'registration_type'
        )

        session_id = request.POST.get('academic_session')

        try:
            academic_session = AcademicSession.objects.get(
                id=session_id
            )
        except (
            AcademicSession.DoesNotExist,
            TypeError,
            ValueError
        ):
            messages.error(
                request,
                'Please select a valid academic session.'
            )
            return redirect('bulk_course_registration')

        registration_pairs = []

        # METHOD 1: MANUAL BULK REGISTRATION

        if registration_type == 'manual':

            student_ids = request.POST.getlist('students')
            offering_ids = request.POST.getlist('offerings')

            if not student_ids or not offering_ids:
                messages.error(
                    request,
                    'Please select at least one student and one course.'
                )
                return redirect('bulk_course_registration')

            selected_students = StudentProfile.objects.filter(
                id__in=student_ids
            )

            selected_offerings = CourseOffering.objects.filter(
                id__in=offering_ids,
                academic_session=academic_session,
                is_active=True
            )

            if (
                selected_students.count() != len(set(student_ids))
                or selected_offerings.count() != len(set(offering_ids))
            ):
                messages.error(
                    request,
                    'One or more selected students or courses are invalid.'
                )
                return redirect('bulk_course_registration')

            registration_pairs = [
                (student, offering)
                for student in selected_students
                for offering in selected_offerings
            ]

        # METHOD 2: EXCEL BULK REGISTRATION

        elif registration_type == 'excel':

            uploaded_file = request.FILES.get('excel_file')

            if not uploaded_file:
                messages.error(
                    request,
                    'Please select an Excel file.'
                )
                return redirect('bulk_course_registration')

            if uploaded_file.size > 5 * 1024 * 1024:
                messages.error(
                    request,
                    'The Excel file must not exceed 5MB.'
                )
                return redirect('bulk_course_registration')

            workbook = None

            try:
                workbook = load_workbook(
                    filename=BytesIO(uploaded_file.read()),
                    read_only=True,
                    data_only=True
                )

                worksheet = workbook['Course Registrations'] \
                    if 'Course Registrations' in workbook.sheetnames \
                    else workbook.active

                rows = worksheet.iter_rows(values_only=True)
                headers = next(rows, None)

                if not headers:
                    raise ValueError(
                        'The Excel file is empty.'
                    )

                normalized_headers = [
                    str(value).strip().lower()
                    if value is not None else ''
                    for value in headers
                ]

                required_headers = {
                    'name',
                    'matric no',
                    'course code'
                }

                if not required_headers.issubset(
                    set(normalized_headers)
                ):
                    raise ValueError(
                        'Excel columns must include Name, Matric No and Course Code.'
                    )

                name_index = normalized_headers.index('name')
                matric_index = normalized_headers.index('matric no')
                course_index = normalized_headers.index('course code')

                # Build a normalised student lookup.
                student_lookup = {}

                for student in StudentProfile.objects.all().only(
                    'id',
                    'matric_number'
                ).iterator():

                    normalised_matric = normalize_identifier(
                        student.matric_number
                    )

                    if normalised_matric:
                        student_lookup.setdefault(
                            normalised_matric,
                            student.id
                        )

                # Load selected-session course offerings.
                offering_lookup = {}

                session_offerings = CourseOffering.objects.filter(
                    academic_session=academic_session,
                    is_active=True
                ).select_related('course')

                for offering in session_offerings:

                    normalised_code = normalize_identifier(
                        offering.course.code
                    )

                    if normalised_code:
                        offering_lookup.setdefault(
                            normalised_code,
                            []
                        ).append(offering)

                seen_pairs = set()
                row_errors = []
                valid_pairs = []

                for row_number, row in enumerate(rows, start=2):

                    if not row or not any(
                        value is not None for value in row
                    ):
                        continue

                    student_name = (
                        str(row[name_index]).strip()
                        if name_index < len(row)
                        and row[name_index] is not None
                        else ''
                    )

                    matric_number = (
                        str(row[matric_index]).strip()
                        if matric_index < len(row)
                        and row[matric_index] is not None
                        else ''
                    )

                    course_code = (
                        str(row[course_index]).strip()
                        if course_index < len(row)
                        and row[course_index] is not None
                        else ''
                    )

                    if (
                        not student_name
                        or not matric_number
                        or not course_code
                    ):
                        row_errors.append(
                            f'Row {row_number}: Name, Matric No or Course Code is missing.'
                        )
                        continue

                    normalised_matric = normalize_identifier(
                        matric_number
                    )

                    normalised_code = normalize_identifier(
                        course_code
                    )

                    pair_key = (
                        normalised_matric,
                        normalised_code
                    )

                    if pair_key in seen_pairs:
                        row_errors.append(
                            f'Row {row_number}: Duplicate student-course entry in Excel.'
                        )
                        continue

                    seen_pairs.add(pair_key)

                    # FIND STUDENT

                    student_id = student_lookup.get(
                        normalised_matric
                    )

                    if not student_id:
                        row_errors.append(
                            f'Row {row_number}: Student with matric number '
                            f'{matric_number} was not found. Please verify the '
                            f'matric number against the university student records.'
                        )
                        continue

                    student = StudentProfile.objects.get(
                        id=student_id
                    )

                    # FIND COURSE OFFERING

                    matching_offerings = offering_lookup.get(
                        normalised_code,
                        []
                    )

                    if not matching_offerings:
                        row_errors.append(
                            f'Row {row_number}: No active course offering '
                            f'was found for {course_code} in the selected session.'
                        )
                        continue

                    if len(matching_offerings) > 1:
                        row_errors.append(
                            f'Row {row_number}: Multiple active offerings '
                            f'were found for {course_code}.'
                        )
                        continue

                    offering = matching_offerings[0]

                    valid_pairs.append((student, offering))

                if row_errors:
                    messages.error(
                        request,
                        'Excel validation failed: '
                        + ' '.join(row_errors[:10])
                    )
                    return redirect('bulk_course_registration')

                if not valid_pairs:
                    messages.error(
                        request,
                        'The Excel file contains no registration records.'
                    )
                    return redirect('bulk_course_registration')

                registration_pairs = valid_pairs

            except Exception as error:
                messages.error(
                    request,
                    f'Unable to process the Excel file: {error}'
                )
                return redirect('bulk_course_registration')

            finally:
                if workbook is not None:
                    workbook.close()

        else:
            messages.error(
                request,
                'Invalid registration method.'
            )
            return redirect('bulk_course_registration')

        # REMOVE DUPLICATE STUDENT-COURSE PAIRS

        unique_pairs = []
        seen_registration_pairs = set()

        for student, offering in registration_pairs:

            pair = (student.id, offering.id)

            if pair not in seen_registration_pairs:
                unique_pairs.append((student, offering))
                seen_registration_pairs.add(pair)

        registration_pairs = unique_pairs

        # SAVE REGISTRATIONS AND HISTORY

        try:
            new_registrations = []
            new_history_records = []

            reactivated_count = 0
            skipped = 0

            with transaction.atomic():

                student_ids = {
                    student.id
                    for student, offering in registration_pairs
                }

                offering_ids = {
                    offering.id
                    for student, offering in registration_pairs
                }

                existing_records = (
                    CourseRegistration.objects
                    .select_for_update()
                    .filter(
                        student_id__in=student_ids,
                        course_offering_id__in=offering_ids
                    )
                )

                existing_map = {
                    (record.student_id, record.course_offering_id): record
                    for record in existing_records
                }

                now = timezone.now()

                for student, offering in registration_pairs:

                    pair = (student.id, offering.id)

                    existing_record = existing_map.get(pair)

                    if existing_record:

                        if existing_record.is_active:
                            skipped += 1
                            continue

                        # REACTIVATE PREVIOUS REGISTRATION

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

                        # CREATE NEW REGISTRATION

                        new_registrations.append(
                            CourseRegistration(
                                student=student,
                                course_offering=offering
                            )
                        )

                # SAVE NEW REGISTRATIONS FIRST

                if new_registrations:

                    CourseRegistration.objects.bulk_create(
                        new_registrations
                    )

                    # CREATE HISTORY FOR NEW REGISTRATIONS

                    for registration in new_registrations:

                        new_history_records.append(
                            CourseRegistrationHistory(
                                registration=registration,
                                started_at=registration.registered_at
                            )
                        )

                # SAVE ALL HISTORY RECORDS

                if new_history_records:

                    CourseRegistrationHistory.objects.bulk_create(
                        new_history_records
                    )

            messages.success(
                request,
                f'{len(new_registrations)} new registration(s) completed, '
                f'{reactivated_count} previous registration(s) reactivated, '
                f'and {skipped} already-active registration(s) skipped.'
            )

        except IntegrityError:
            messages.error(
                request,
                'Registration could not be completed because of a database conflict. '
                'Please check the records and try again.'
            )

        except Exception:
            messages.error(
                request,
                'Registration could not be completed. '
                'No partial registration changes were saved. '
                'Please try again.'
            )

        return redirect('course_registration_management')

    context = {
        'faculties': faculties,
        'departments': departments,
        'students': students,
        'sessions': sessions,
        'offerings': offerings,
    }

    return render(
        request,
        'academics/bulk_course_registration.html',
        context
    )
