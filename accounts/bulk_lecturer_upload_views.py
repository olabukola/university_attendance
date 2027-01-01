
from io import BytesIO
import secrets

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction, IntegrityError
from django.http import HttpResponse
from django.shortcuts import render, redirect

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from accounts.models import User, LecturerProfile
from academics.models import Faculty, Department


MAX_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_LECTURERS = 1000

REQUIRED_COLUMNS = [
    'first_name',
    'last_name',
    'email',
    'staff_id',
    'faculty_code',
    'department_code',
]

ALL_COLUMNS = REQUIRED_COLUMNS + ['phone_number']


def is_admin(request):
    return (
        request.user.is_authenticated
        and request.user.role == 'ADMIN'
    )


def lecturer_upload_context():
    return {
        'faculties': Faculty.objects.all().order_by('name'),
        'departments': Department.objects.select_related(
            'faculty'
        ).all().order_by('name'),
    }


@login_required
def download_lecturer_template(request):

    if not is_admin(request):
        return redirect('login')

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Lecturer Upload'

    worksheet.append(ALL_COLUMNS)

    for cell in worksheet[1]:
        cell.font = Font(bold=True)

    worksheet.append([
        'John',
        'Doe',
        'john.lecturer@example.com',
        'STAFF001',
        'SCI',
        'CSE',
        '08012345678'
    ])

    worksheet.append([
        'Jane',
        'Smith',
        'jane.lecturer@example.com',
        'STAFF002',
        'SCI',
        'CSE',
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
        'attachment; filename="EL-Amin_Lecturer_Upload_Template.xlsx"'
    )

    return response


@login_required
def bulk_lecturer_upload(request):

    if not is_admin(request):
        return redirect('login')

    context = lecturer_upload_context()

    if request.method == 'POST':

        uploaded_file = request.FILES.get('lecturer_file')

        if not uploaded_file:
            context['error'] = 'Please select an Excel file.'
            return render(
                request,
                'accounts/bulk_lecturer_upload.html',
                context
            )

        if not uploaded_file.name.lower().endswith('.xlsx'):
            context['error'] = 'Only Excel .xlsx files are allowed.'
            return render(
                request,
                'accounts/bulk_lecturer_upload.html',
                context
            )

        if uploaded_file.size > MAX_UPLOAD_SIZE:
            context['error'] = 'File size must not exceed 5MB.'
            return render(
                request,
                'accounts/bulk_lecturer_upload.html',
                context
            )

        try:
            workbook = load_workbook(
                uploaded_file,
                data_only=True
            )
            worksheet = workbook.active

        except Exception:
            context['error'] = 'Unable to read the Excel file.'
            return render(
                request,
                'accounts/bulk_lecturer_upload.html',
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
                'Missing columns: ' + ', '.join(missing_columns)
            )
            return render(
                request,
                'accounts/bulk_lecturer_upload.html',
                context
            )

        if worksheet.max_row - 1 > MAX_LECTURERS:
            context['error'] = (
                f'Maximum upload is {MAX_LECTURERS} lecturers.'
            )
            return render(
                request,
                'accounts/bulk_lecturer_upload.html',
                context
            )

        column_positions = {
            column: headers.index(column)
            for column in headers
        }

        results = []
        seen_emails = set()
        seen_staff_ids = set()

        for row_number, row in enumerate(
            worksheet.iter_rows(min_row=2, values_only=True),
            start=2
        ):

            if not any(value is not None for value in row):
                continue

            data = {}

            for column in ALL_COLUMNS:
                position = column_positions.get(column)

                data[column] = (
                    row[position]
                    if position is not None and position < len(row)
                    else None
                )

            first_name = str(data['first_name'] or '').strip()
            last_name = str(data['last_name'] or '').strip()
            email = str(data['email'] or '').strip().lower()
            staff_id = str(data['staff_id'] or '').strip()
            faculty_code = str(data['faculty_code'] or '').strip()
            department_code = str(
                data['department_code'] or ''
            ).strip()
            phone_number = str(data['phone_number'] or '').strip()

            status = 'Failed'
            message = ''
            temporary_password = ''

            try:

                if not all([
                    first_name,
                    last_name,
                    email,
                    staff_id,
                    faculty_code,
                    department_code
                ]):
                    raise ValueError('Required fields cannot be empty.')

                validate_email(email)

                if email in seen_emails:
                    raise ValueError('Duplicate email in uploaded file.')

                if staff_id in seen_staff_ids:
                    raise ValueError('Duplicate staff ID in uploaded file.')

                if User.objects.filter(email=email).exists():
                    raise ValueError('Email already exists.')

                if LecturerProfile.objects.filter(
                    staff_id=staff_id
                ).exists():
                    raise ValueError('Staff ID already exists.')

                faculty = Faculty.objects.get(
                    code__iexact=faculty_code
                )

                department = Department.objects.get(
                    code__iexact=department_code,
                    faculty=faculty
                )

                temporary_password = secrets.token_urlsafe(10)

                with transaction.atomic():

                    user = User.objects.create_user(
                        email=email,
                        password=temporary_password,
                        first_name=first_name,
                        last_name=last_name,
                        role='LECTURER',
                        phone_number=phone_number or None,
                        is_active=True,
                        must_change_password=True
                    )

                    LecturerProfile.objects.create(
                        user=user,
                        staff_id=staff_id,
                        department=department
                    )

                status = 'Successful'
                message = 'Lecturer registered successfully.'

                seen_emails.add(email)
                seen_staff_ids.add(staff_id)

            except Faculty.DoesNotExist:
                message = 'Faculty code does not exist.'

            except Department.DoesNotExist:
                message = 'Department code does not belong to the selected faculty or does not exist.'

            except Faculty.MultipleObjectsReturned:
                message = 'Faculty code is not unique.'

            except Department.MultipleObjectsReturned:
                message = 'Department code is not unique.'

            except ValidationError:
                message = 'Invalid email address.'

            except IntegrityError:
                message = 'Duplicate record or database constraint error.'

            except ValueError as error:
                message = str(error)

            except Exception as error:
                message = f'Registration failed: {error}'

            results.append([
                row_number,
                first_name,
                last_name,
                email,
                staff_id,
                faculty_code,
                department_code,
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
            'Staff ID',
            'Faculty Code',
            'Department Code',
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
            'attachment; filename="EL-Amin_Lecturer_Upload_Results.xlsx"'
        )

        return response

    return render(
        request,
        'accounts/bulk_lecturer_upload.html',
        context
    )
