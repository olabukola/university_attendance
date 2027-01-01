
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction, IntegrityError
from django.http import HttpResponse
from django.shortcuts import render, redirect

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from .models import Course, Faculty, Department, Semester


MAX_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_COURSES = 500

REQUIRED_COLUMNS = ['code', 'title']


def is_admin(request):
    return (
        request.user.is_authenticated
        and request.user.role == 'ADMIN'
    )


def upload_context():
    return {
        'faculties': Faculty.objects.all().order_by('name'),
        'departments': Department.objects.select_related(
            'faculty'
        ).order_by('name'),
        'semesters': Semester.objects.all().order_by('name'),
    }


@login_required
def download_course_template(request):

    if not is_admin(request):
        return redirect('dashboard')

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Course Upload'

    sheet.append(['code', 'title'])

    sheet.append(['LAW201', 'Example Course One'])
    sheet.append(['LAW202', 'Example Course Two'])

    for cell in sheet[1]:
        cell.font = Font(bold=True)

    sheet.column_dimensions['A'].width = 20
    sheet.column_dimensions['B'].width = 45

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
        'attachment; filename="EL-Amin_Bulk_Course_Template.xlsx"'
    )

    return response


@login_required
def bulk_course_upload(request):

    if not is_admin(request):
        return redirect('dashboard')

    context = upload_context()

    if request.method == 'GET':
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    faculty_id = request.POST.get('faculty')
    department_id = request.POST.get('department')
    level = request.POST.get('level')
    semester_id = request.POST.get('semester')

    if not all([faculty_id, department_id, level, semester_id]):
        context['error'] = 'Please complete all course selection fields.'
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    try:
        department = Department.objects.get(
            pk=department_id,
            faculty_id=faculty_id
        )

        semester = Semester.objects.get(pk=semester_id)
        level = int(level)

        if level not in [100, 200, 300, 400, 500, 600]:
            raise ValueError

    except (Department.DoesNotExist, Semester.DoesNotExist, ValueError):
        context['error'] = 'Invalid faculty, department, level or semester.'
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    uploaded_file = request.FILES.get('course_file')

    if not uploaded_file:
        context['error'] = 'Please select an Excel file.'
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    if uploaded_file.size > MAX_UPLOAD_SIZE:
        context['error'] = 'The Excel file must not exceed 5 MB.'
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    if not uploaded_file.name.lower().endswith('.xlsx'):
        context['error'] = 'Please upload an Excel (.xlsx) file.'
        return render(
            request,
            'academics/bulk_course_upload.html',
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
                'academics/bulk_course_upload.html',
                context
            )

        positions = {
            name: headers.index(name)
            for name in headers if name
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
            'Please use the official template.'
        )
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    if len(rows) > MAX_COURSES:
        context['error'] = (
            f'A maximum of {MAX_COURSES} courses can be uploaded at once.'
        )
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    valid_courses = []
    errors = []
    seen_codes = set()

    for row_number, row in enumerate(rows, start=2):

        code_position = positions['code']
        title_position = positions['title']

        code = (
            str(row[code_position]).strip().upper()
            if code_position < len(row) and row[code_position] is not None
            else ''
        )

        title = (
            str(row[title_position]).strip()
            if title_position < len(row) and row[title_position] is not None
            else ''
        )

        if not code and not title:
            continue

        error = None

        if not code:
            error = 'Course code is required.'

        elif not title:
            error = 'Course title is required.'

        elif len(code) > 20:
            error = 'Course code exceeds 20 characters.'

        elif len(title) > 200:
            error = 'Course title exceeds 200 characters.'

        elif code in seen_codes:
            error = 'Duplicate course code in uploaded file.'

        elif Course.objects.filter(code__iexact=code).exists():
            error = 'Course code already exists in the database.'

        if error:
            errors.append([row_number, code, title, error])
        else:
            seen_codes.add(code)
            valid_courses.append({
                'code': code,
                'title': title,
            })

    if not valid_courses and not errors:
        context['error'] = 'The Excel file contains no course records.'
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    if errors:
        context['errors'] = errors
        context['error'] = (
            'Upload rejected. Correct the errors listed below '
            'and upload the corrected workbook.'
        )
        context['valid_count'] = len(valid_courses)
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    try:
        with transaction.atomic():

            Course.objects.bulk_create([
                Course(
                    department=department,
                    code=item['code'],
                    title=item['title'],
                    level=level,
                    semester=semester
                )
                for item in valid_courses
            ])

    except IntegrityError:
        context['error'] = (
            'Upload rejected because a duplicate course code '
            'or database constraint was detected.'
        )
        return render(
            request,
            'academics/bulk_course_upload.html',
            context
        )

    messages.success(
        request,
        f'{len(valid_courses)} courses uploaded successfully '
        f'for {department.name}, {level} Level.'
    )

    return redirect('course_pool')
