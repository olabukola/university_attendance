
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
            'course__department',
            'academic_session',
            'lecturer'
        ).order_by(
            'course__code',
            'academic_session__name'
        )
    }


@login_required
def download_student_template(request):

    if not is_admin(request):
        return redirect('login')

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Student Upload'

    worksheet.append(ALL_COLUMNS)

    for cell in worksheet[1]:
        cell.font = Font(bold=True)

    worksheet.append([
        'John',
        'Doe',
        'john@example.com',
        'ELU/2026/001',
        'CSE',
        '400',
        '08012345678'
    ])

    worksheet.append([
        'Jane',
        'Smith',
        'jane@example.com',
        'ELU/2026/002',
        'CSE',
        '400',
        '08087654321'
    ])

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
        return redirect('login')

    context = upload_page_context()

    if request.method == 'POST':

        course_offering_id = request.POST.get('course_offering')
        uploaded_file = request.FILES.get('student_file')

        if not course_offering_id:
            context['error'] = 'Please select a course offering.'
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        if not uploaded_file:
            context['error'] = 'Please select an Excel file.'
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        if not uploaded_file.name.lower().endswith('.xlsx'):
            context['error'] = 'Only Excel .xlsx files are allowed.'
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        if uploaded_file.size > MAX_UPLOAD_SIZE:
            context['error'] = 'File size must not exceed 5MB.'
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        course_offering = get_object_or_404(
            CourseOffering.objects.select_related(
                'course',
                'course__department',
                'academic_session',
                'lecturer'
            ),
            id=course_offering_id,
            is_active=True
        )

        try:
            workbook = load_workbook(
                uploaded_file,
                data_only=True
            )
            worksheet = workbook.active

        except Exception:
            context['error'] = (
                'The uploaded Excel file could not be read.'
            )
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        headers = [
            str(cell.value).strip().lower()
            if cell.value is not None else ''
            for cell in worksheet[1]
        ]

        missing_columns = [
            column for column in REQUIRED_COLUMNS
            if column not in headers
        ]

        if missing_columns:
            context['error'] = (
                'Missing required columns: '
                + ', '.join(missing_columns)
            )
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        if worksheet.max_row - 1 > MAX_STUDENTS:
            context['error'] = (
                f'You can upload a maximum of '
                f'{MAX_STUDENTS} students at a time.'
            )
            return render(
                request,
                'accounts/bulk_student_upload.html',
                context
            )

        column_positions = {
            column: headers.index(column)
            for column in set(ALL_COLUMNS)
            if column in headers
        }

        results = []

        seen_emails = set()
        seen_matric_numbers = set()

        for row_number, row in enumerate(
            worksheet.iter_rows(min_row=2, values_only=True),
            start=2
        ):

            if not any(
                value is not None and str(value).strip()
                for value in row
            ):
                continue

            data = {}

            for column in ALL_COLUMNS:
                position = column_positions.get(column)

                data[column] = (
                    row[position]
                    if position is not None and position < len(row)
                    else None
                )

            first_name = str(
                data['first_name'] or ''
            ).strip()

            last_name = str(
                data['last_name'] or ''
            ).strip()

            email = str(
                data['email'] or ''
            ).strip().lower()

            matric_number = str(
                data['matric_number'] or ''
            ).strip()

            department_code = str(
                data['department_code'] or ''
            ).strip()

            level = str(
                data['level'] or ''
            ).strip()

            phone_number = str(
                data['phone_number'] or ''
            ).strip()

            status = 'Failed'
            message = ''
            temporary_password = ''

            try:

                if not all([
                    first_name,
                    last_name,
                    email,
                    matric_number,
                    department_code,
                    level
                ]):
                    raise ValueError(
                        'One or more required fields are empty.'
                    )

                validate_email(email)

                if email in seen_emails:
                    raise ValueError(
                        'Duplicate email in uploaded file.'
                    )

                if matric_number in seen_matric_numbers:
                    raise ValueError(
                        'Duplicate matriculation number in uploaded file.'
                    )

                if User.objects.filter(email__iexact=email).exists():
                    raise ValueError(
                        'Email already exists in the system.'
                    )

                if StudentProfile.objects.filter(
                    matric_number__iexact=matric_number
                ).exists():
                    raise ValueError(
                        'Matriculation number already exists.'
                    )

                department = Department.objects.get(
                    code__iexact=department_code
                )

                if department != course_offering.course.department:
                    raise ValueError(
                        'Student department does not match '
                        'the selected course offering.'
                    )

                if not level.isdigit():
                    raise ValueError(
                        'Level must be numeric.'
                    )

                if int(level) != course_offering.course.level:
                    raise ValueError(
                        'Student level does not match '
                        'the selected course offering.'
                    )

                temporary_password = secrets.token_urlsafe(12)

                with transaction.atomic():

                    user = User.objects.create_user(
                        email=email,
                        password=temporary_password,
                        first_name=first_name,
                        last_name=last_name,
                        role='STUDENT',
                        phone_number=phone_number or None,
                        is_active=True,
                        must_change_password=True
                    )

                    student = StudentProfile.objects.create(
                        user=user,
                        matric_number=matric_number,
                        department=department,
                        level=int(level)
                    )

                    CourseRegistration.objects.create(
                        student=student,
                        course_offering=course_offering
                    )

                status = 'Successful'
                message = 'Student registered successfully.'

                seen_emails.add(email)
                seen_matric_numbers.add(matric_number)

            except Department.DoesNotExist:
                message = 'Department code does not exist.'

            except Department.MultipleObjectsReturned:
                message = 'Department code is not unique.'

            except ValidationError:
                message = 'Invalid email address.'

            except IntegrityError:
                message = (
                    'Registration failed because of an existing '
                    'record or database constraint.'
                )

            except ValueError as error:
                message = str(error)

            except Exception as error:
                message = (
                    'An unexpected error occurred: '
                    + str(error)
                )

            results.append([
                row_number,
                first_name,
                last_name,
                email,
                matric_number,
                department_code,
                level,
                status,
                message,
                temporary_password
            ])

        result_workbook = Workbook()
        result_sheet = result_workbook.active
        result_sheet.title = 'Upload Results'

        result_headers = [
            'Excel Row',
            'First Name',
            'Last Name',
            'Email',
            'Matric Number',
            'Department Code',
            'Level',
            'Status',
            'Message',
            'Temporary Password'
        ]

        result_sheet.append(result_headers)

        for cell in result_sheet[1]:
            cell.font = Font(bold=True)

        for result in results:
            result_sheet.append(result)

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
            'attachment; filename="EL-Amin_Student_Upload_Results.xlsx"'
        )

        return response

    return render(
        request,
        'accounts/bulk_student_upload.html',
        context
    )
