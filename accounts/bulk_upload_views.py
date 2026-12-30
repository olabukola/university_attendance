
from io import BytesIO
import secrets

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction, IntegrityError
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from accounts.models import User, StudentProfile
from academics.models import CourseOffering, Department, CourseRegistration


MAX_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_STUDENTS = 1000

REQUIRED_COLUMNS = [
    'first_name',
    'last_name',
    'email',
    'matric_number',
    'department_code',
    'level',
]

ALL_COLUMNS = REQUIRED_COLUMNS + ['phone_number']


def is_admin(request):
    return (
        request.user.is_authenticated
        and request.user.role == 'ADMIN'
    )


def upload_page_context():
    return {
        'course_offerings': CourseOffering.objects.filter(
            is_active=True
        ).select_related(
            'course',
            'academic_session',
            'course__department'
        ).order_by(
            'course__code',
            'academic_session__name'
        )
    }


@login_required
def download_student_template(request):

    if not is_admin(request):
        return redirect('dashboard')

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Student Upload'

    headers = [
        'first_name',
        'last_name',
        'email',
        'matric_number',
        'department_code',
        'level',
        'phone_number',
    ]

    sheet.append(headers)

    sheet.append([
        'John',
        'Doe',
        'john@example.com',
        'ELU/2026/001',
        'CSC',
        100,
        '08012345678',
    ])

    sheet.append([
        'Jane',
        'Smith',
        'jane@example.com',
        'ELU/2026/002',
        'CSC',
        100,
        '08087654321',
    ])

    for cell in sheet[1]:
        cell.font = Font(bold=True)

    widths = [18, 18, 30, 22, 20, 12, 20]

    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[
            sheet.cell(row=1, column=index).column_letter
        ].width = width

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
        'attachment; filename="EL-Amin_Student_Upload_Template.xlsx"'
    )

    return response


@login_required
def bulk_student_upload(request):

    if not is_admin(request):
        return redirect('dashboard')

    context = upload_page_context()

    if request.method == 'GET':
        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    course_offering_id = request.POST.get('course_offering')

    if not course_offering_id:
        context['error'] = 'Please select a course offering.'
        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    course_offering = get_object_or_404(
        CourseOffering.objects.select_related(
            'course',
            'course__department',
            'academic_session'
        ),
        pk=course_offering_id,
        is_active=True
    )

    uploaded_file = request.FILES.get('student_file')

    if not uploaded_file:
        context['error'] = 'Please select an Excel file.'
        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    if uploaded_file.size > MAX_UPLOAD_SIZE:
        context['error'] = 'The Excel file must not exceed 5 MB.'
        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    if not uploaded_file.name.lower().endswith('.xlsx'):
        context['error'] = 'Please upload an Excel (.xlsx) file.'
        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    try:
        workbook = load_workbook(
            uploaded_file,
            read_only=True,
            data_only=True
        )

        sheet = workbook.active

        header_row = next(
            sheet.iter_rows(
                min_row=1,
                max_row=1,
                values_only=True
            )
        )

        headers = [
            str(cell).strip().lower().replace(' ', '_')
            if cell is not None else ''
            for cell in header_row
        ]

        missing_columns = [
            column for column in REQUIRED_COLUMNS
            if column not in headers
        ]

        if missing_columns:
            workbook.close()

            context['error'] = (
                'Missing required columns: '
                + ', '.join(missing_columns)
            )

            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        column_positions = {
            name: headers.index(name)
            for name in headers
            if name
        }

        rows = list(
            sheet.iter_rows(
                min_row=2,
                values_only=True
            )
        )

        workbook.close()

    except Exception:
        context['error'] = (
            'The Excel file could not be read. '
            'Please use the official upload template.'
        )

        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    if len(rows) > MAX_STUDENTS:
        context['error'] = (
            f'A maximum of {MAX_STUDENTS} students can be '
            'uploaded at a time.'
        )

        return render(
            request,
            'accounts/bulk_student_upload.html',
            context
        )

    results = []

    seen_emails = set()
    seen_matric_numbers = set()

    created_count = 0
    failed_count = 0

    valid_levels = {
        int(choice[0])
        for choice in StudentProfile._meta.get_field(
            'level'
        ).choices
    }

    course_department = course_offering.course.department
    course_level = course_offering.course.level

    for row_number, row in enumerate(rows, start=2):

        values = {}

        for column in ALL_COLUMNS:

            position = column_positions.get(column)

            values[column] = (
                row[position]
                if position is not None and position < len(row)
                else None
            )

        if not any(
            value is not None
            for value in values.values()
        ):
            continue

        first_name = str(
            values['first_name'] or ''
        ).strip()

        last_name = str(
            values['last_name'] or ''
        ).strip()

        email = str(
            values['email'] or ''
        ).strip().lower()

        matric_number = str(
            values['matric_number'] or ''
        ).strip().upper()

        department_code = str(
            values['department_code'] or ''
        ).strip()

        phone_number = str(
            values['phone_number'] or ''
        ).strip()

        try:
            level_value = values['level']

            if level_value is None:
                level = None
            else:
                level = int(level_value)

        except (ValueError, TypeError, OverflowError):
            level = None

        error = None
        department = None

        if not first_name or not last_name:
            error = 'First name and last name are required.'

        elif not email:
            error = 'Email address is required.'

        else:
            try:
                validate_email(email)
            except ValidationError:
                error = 'Please provide a valid email address.'

        if error is None and len(email) > 254:
            error = 'Email address exceeds the allowed length.'

        if error is None and not matric_number:
            error = 'Matriculation number is required.'

        if error is None and not department_code:
            error = 'Department code is required.'

        if error is None and level not in valid_levels:
            error = 'Invalid student level.'

        if error is None and email in seen_emails:
            error = 'Duplicate email in uploaded file.'

        if error is None and matric_number in seen_matric_numbers:
            error = 'Duplicate matriculation number in uploaded file.'

        if error is None and User.objects.filter(
            email__iexact=email
        ).exists():
            error = 'Email address already exists.'

        if error is None and StudentProfile.objects.filter(
            matric_number__iexact=matric_number
        ).exists():
            error = 'Matriculation number already exists.'

        if error is None:

            department = Department.objects.filter(
                code__iexact=department_code
            ).first()

            if department is None:
                error = 'Department code does not exist.'

        if error is None and department.id != course_department.id:
            error = (
                'Student department does not match the selected '
                'course department.'
            )

        if error is None and level != course_level:
            error = (
                'Student level does not match the selected '
                'course level.'
            )

        if error:

            failed_count += 1

            results.append([
                row_number,
                matric_number,
                email,
                '',
                'FAILED',
                error,
            ])

            continue

        temporary_password = secrets.token_urlsafe(12)

        try:

            with transaction.atomic():

                user = User.objects.create_user(
                    email=email,
                    password=temporary_password,
                    first_name=first_name,
                    last_name=last_name,
                    role='STUDENT',
                    phone_number=phone_number,
                    is_active=True,
                    must_change_password=True,
                )

                student = StudentProfile.objects.create(
                    user=user,
                    matric_number=matric_number,
                    department=department,
                    level=level,
                )

                CourseRegistration.objects.create(
                    student=student,
                    course_offering=course_offering,
                )

            created_count += 1

            seen_emails.add(email)
            seen_matric_numbers.add(matric_number)

            results.append([
                row_number,
                matric_number,
                email,
                temporary_password,
                'SUCCESS',
                'Account created. Student must change password at first login.',
            ])

        except IntegrityError:

            failed_count += 1

            results.append([
                row_number,
                matric_number,
                email,
                '',
                'FAILED',
                'A duplicate or database constraint prevented creation.',
            ])

        except Exception:

            failed_count += 1

            results.append([
                row_number,
                matric_number,
                email,
                '',
                'FAILED',
                'An unexpected error prevented account creation.',
            ])

    result_workbook = Workbook()
    result_sheet = result_workbook.active
    result_sheet.title = 'Upload Results'

    result_sheet.append([
        'EL-Amin University, Minna'
    ])

    result_sheet.append([
        'BULK STUDENT ACCOUNT CREATION AND COURSE REGISTRATION'
    ])

    result_sheet.append([
        'Selected Course',
        str(course_offering)
    ])

    result_sheet.append([
        'Academic Session',
        course_offering.academic_session.name
    ])

    result_sheet.append([
        'Successfully Created',
        created_count
    ])

    result_sheet.append([
        'Failed Records',
        failed_count
    ])

    result_sheet.append([])

    result_sheet.append([
        'Excel Row',
        'Matric Number',
        'Email',
        'Temporary Password',
        'Status',
        'Details',
    ])

    for cell in result_sheet[8]:
        cell.font = Font(bold=True)

    for result in results:
        result_sheet.append(result)

    widths = [14, 22, 30, 25, 15, 65]

    for index, width in enumerate(widths, start=1):
        result_sheet.column_dimensions[
            result_sheet.cell(row=8, column=index).column_letter
        ].width = width

    output = BytesIO()
    result_workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            'application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet'
        )
    )

    response['Content-Disposition'] = (
        'attachment; filename="EL-Amin_Bulk_Upload_Results.xlsx"'
    )

    return response
