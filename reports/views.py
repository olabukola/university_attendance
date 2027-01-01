
from io import BytesIO

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import HttpResponse

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from attendance.models import AttendanceSession, AttendanceRecord
from accounts.models import StudentProfile

from academics.models import (
    CourseRegistration,
    CourseRegistrationHistory,
    CourseOffering,
    AcademicSession,
    Semester,
    Department,
    Course,
)

# ==========================================================
# EXPECTED STUDENTS FOR AN ATTENDANCE SESSION
# REGISTRATION HISTORY-AWARE CALCULATION
# ==========================================================

def get_expected_student_ids_for_session(session):

    registrations = CourseRegistration.objects.filter(
        course_offering=session.course_offering
    ).select_related(
        'student'
    ).prefetch_related(
        'history'
    )

    expected_student_ids = set()

    for registration in registrations:

        history_records = list(registration.history.all())

        if history_records:

            # Use registration history for records that have history.
            for history in history_records:

                started_before_session_ended = (
                    history.started_at <= session.end_time
                )

                registration_overlapped_session = (
                    history.ended_at is None
                    or history.ended_at >= session.start_time
                )

                if (
                    started_before_session_ended
                    and registration_overlapped_session
                ):
                    expected_student_ids.add(
                        registration.student_id
                    )
                    break

        else:

            # Fallback for older registrations without history.
            registered_before_session_ended = (
                registration.registered_at <= session.end_time
            )

            not_deregistered_before_session = (
                registration.deregistered_at is None
                or registration.deregistered_at >= session.start_time
            )

            if (
                registered_before_session_ended
                and not_deregistered_before_session
            ):
                expected_student_ids.add(
                    registration.student_id
                )

    return expected_student_ids

# ==========================================================
# ADMINISTRATOR ATTENDANCE ANALYTICS CALCULATION
# ==========================================================

def calculate_attendance_analytics(
    academic_session_id=None,
    semester_id=None,
    department_id=None,
    course_id=None
):

    sessions = AttendanceSession.objects.filter(
        session_status=AttendanceSession.Status.COMPLETED
    ).select_related(
        'course_offering__course__department',
        'course_offering__academic_session',
        'course_offering__course__semester'
    ).order_by(
        'session_date',
        'start_time'
    )

    if academic_session_id:
        sessions = sessions.filter(
            course_offering__academic_session_id=academic_session_id
        )

    if semester_id:
        sessions = sessions.filter(
            course_offering__course__semester_id=semester_id
        )

    if department_id:
        sessions = sessions.filter(
            course_offering__course__department_id=department_id
        )

    if course_id:
        sessions = sessions.filter(
            course_offering__course_id=course_id
        )

    overall = {
        'total_sessions': 0,
        'expected': 0,
        'present': 0,
        'late': 0,
        'absent': 0,
        'attendance_rate': 0,
    }

    departmental_data = {}

    for session in sessions:

        expected_student_ids = (
            get_expected_student_ids_for_session(session)
        )

        expected_count = len(expected_student_ids)

        attendance_records = AttendanceRecord.objects.filter(
            attendance_session=session,
            student_id__in=expected_student_ids
        )

        present_count = attendance_records.filter(
            status=AttendanceRecord.Status.PRESENT
        ).count()

        late_count = attendance_records.filter(
            status=AttendanceRecord.Status.LATE
        ).count()

        attended_count = present_count + late_count

        absent_count = max(
            expected_count - attended_count,
            0
        )

        department = session.course_offering.course.department
        department_key = department.id

        if department_key not in departmental_data:
            departmental_data[department_key] = {
                'department': department.name,
                'total_sessions': 0,
                'expected': 0,
                'present': 0,
                'late': 0,
                'absent': 0,
                'attendance_rate': 0,
            }

        department_summary = departmental_data[department_key]

        department_summary['total_sessions'] += 1
        department_summary['expected'] += expected_count
        department_summary['present'] += present_count
        department_summary['late'] += late_count
        department_summary['absent'] += absent_count

        overall['total_sessions'] += 1
        overall['expected'] += expected_count
        overall['present'] += present_count
        overall['late'] += late_count
        overall['absent'] += absent_count

    total_attended = overall['present'] + overall['late']

    if overall['expected'] > 0:
        overall['attendance_rate'] = round(
            (total_attended / overall['expected']) * 100,
            2
        )

    for department_summary in departmental_data.values():

        department_attended = (
            department_summary['present']
            + department_summary['late']
        )

        if department_summary['expected'] > 0:
            department_summary['attendance_rate'] = round(
                (
                    department_attended
                    / department_summary['expected']
                ) * 100,
                2
            )

    departmental_results = sorted(
        departmental_data.values(),
        key=lambda item: item['attendance_rate'],
        reverse=True
    )

    return {
        'overall': overall,
        'departmental_results': departmental_results,
    }

# ==========================================================
# CENTRAL ATTENDANCE CALCULATION
# ==========================================================

def calculate_student_attendance(student):

    registrations = CourseRegistration.objects.filter(
        student=student,
        is_active=True
    ).select_related(
        'course_offering__course',
        'course_offering__academic_session'
    ).order_by(
        'course_offering__course__code'
    )

    course_reports = []

    totals = {
        'total_sessions': 0,
        'total_attended': 0,
        'total_absent': 0,
        'total_present': 0,
        'total_late': 0,
    }

    for registration in registrations:

        course_offering = registration.course_offering

        sessions = AttendanceSession.objects.filter(
            course_offering=course_offering,
            session_status=AttendanceSession.Status.COMPLETED,
            session_date__lte=timezone.localdate()
        )

        expected = sessions.count()

        records = AttendanceRecord.objects.filter(
            attendance_session__in=sessions,
            student=student
        )

        present = records.filter(
            status=AttendanceRecord.Status.PRESENT
        ).count()

        late = records.filter(
            status=AttendanceRecord.Status.LATE
        ).count()

        attended = present + late

        absent = max(expected - attended, 0)

        percentage = (
            round((attended / expected) * 100, 2)
            if expected > 0 else 0
        )

        course_reports.append({
            'course': course_offering.course,
            'academic_session': course_offering.academic_session,
            'expected': expected,
            'attended': attended,
            'absent': absent,
            'present': present,
            'late': late,
            'percentage': percentage,
        })

        totals['total_sessions'] += expected
        totals['total_attended'] += attended
        totals['total_absent'] += absent
        totals['total_present'] += present
        totals['total_late'] += late

    totals['attendance_percentage'] = (
        round(
            (totals['total_attended'] / totals['total_sessions']) * 100,
            2
        )
        if totals['total_sessions'] > 0 else 0
    )

    return course_reports, totals


# ==========================================================
# STUDENT LOOKUP
# ==========================================================

def get_student_by_matric_number(matric_number):

    try:
        return StudentProfile.objects.select_related(
            'user',
            'department'
        ).get(
            matric_number=matric_number
        )

    except StudentProfile.DoesNotExist:
        return None


# ==========================================================
# GENERAL ADMINISTRATOR ATTENDANCE REPORT
# WITH ADVANCED FILTERING
# ==========================================================

@login_required
def attendance_report(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    # ------------------------------------------------------
    # GET FILTER VALUES
    # ------------------------------------------------------

    academic_session_id = request.GET.get(
        'academic_session', ''
    ).strip()

    semester_id = request.GET.get(
        'semester', ''
    ).strip()

    department_id = request.GET.get(
        'department', ''
    ).strip()

    course_id = request.GET.get(
        'course', ''
    ).strip()

    # ------------------------------------------------------
    # FILTER OPTIONS
    # ------------------------------------------------------

    academic_sessions = AcademicSession.objects.all().order_by(
        '-name'
    )

    semesters = Semester.objects.all().order_by(
        'name'
    )

    departments = Department.objects.select_related(
        'faculty'
    ).order_by(
        'name'
    )

    courses = Course.objects.select_related(
        'department',
        'semester'
    ).order_by(
        'code'
    )

    # ------------------------------------------------------
    # VALIDATE FILTER VALUES
    # ------------------------------------------------------

    filters = {}

    if academic_session_id:

        if academic_sessions.filter(
            id=academic_session_id
        ).exists():

            filters[
                'course_offering__academic_session_id'
            ] = academic_session_id

        else:
            academic_session_id = ''

    if semester_id:

        if semesters.filter(
            id=semester_id
        ).exists():

            filters[
                'course_offering__course__semester_id'
            ] = semester_id

        else:
            semester_id = ''

    if department_id:

        if departments.filter(
            id=department_id
        ).exists():

            filters[
                'course_offering__course__department_id'
            ] = department_id

        else:
            department_id = ''

    if course_id:

        if courses.filter(
            id=course_id
        ).exists():

            filters[
                'course_offering__course_id'
            ] = course_id

        else:
            course_id = ''

    # ------------------------------------------------------
    # APPLY FILTERS
    # ------------------------------------------------------

    filtered_sessions = AttendanceSession.objects.filter(
        **filters
    )

    completed_sessions = filtered_sessions.filter(
        session_status=AttendanceSession.Status.COMPLETED
    )

    # ------------------------------------------------------
    # ATTENDANCE SUMMARY
    # ------------------------------------------------------

    total_sessions = completed_sessions.count()

    open_sessions = filtered_sessions.filter(
        is_open=True,
        session_status=AttendanceSession.Status.SCHEDULED
    ).count()

    closed_sessions = total_sessions

    cancelled_sessions = filtered_sessions.filter(
        session_status=AttendanceSession.Status.CANCELLED
    ).count()

    total_records = AttendanceRecord.objects.filter(
        attendance_session__in=completed_sessions
    ).count()

    present_records = AttendanceRecord.objects.filter(
        attendance_session__in=completed_sessions,
        status=AttendanceRecord.Status.PRESENT
    ).count()

    late_records = AttendanceRecord.objects.filter(
        attendance_session__in=completed_sessions,
        status=AttendanceRecord.Status.LATE
    ).count()

    # ------------------------------------------------------
    # RECENT ATTENDANCE SESSIONS
    # ------------------------------------------------------

    recent_sessions = filtered_sessions.select_related(
        'course_offering__course',
        'course_offering__course__department',
        'course_offering__course__semester',
        'course_offering__lecturer__user',
        'course_offering__academic_session'
    ).order_by(
        '-created_at'
    )[:10]

    # ------------------------------------------------------
    # PAGE CONTEXT
    # ------------------------------------------------------

    context = {
        'total_sessions': total_sessions,
        'open_sessions': open_sessions,
        'closed_sessions': closed_sessions,
        'cancelled_sessions': cancelled_sessions,
        'total_records': total_records,
        'present_records': present_records,
        'late_records': late_records,

        'recent_sessions': recent_sessions,

        'academic_sessions': academic_sessions,
        'semesters': semesters,
        'departments': departments,
        'courses': courses,

        'selected_academic_session': academic_session_id,
        'selected_semester': semester_id,
        'selected_department': department_id,
        'selected_course': course_id,
    }

    return render(
        request,
        'reports/attendance_report.html',
        context
    )


# ==========================================================
# ADMINISTRATOR ATTENDANCE ANALYTICS VIEW
# ==========================================================

@login_required
def attendance_analytics(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    # GET FILTER VALUES
    academic_session_id = request.GET.get(
        'academic_session', ''
    ).strip()

    semester_id = request.GET.get(
        'semester', ''
    ).strip()

    department_id = request.GET.get(
        'department', ''
    ).strip()

    course_id = request.GET.get(
        'course', ''
    ).strip()

    # FILTER OPTIONS
    academic_sessions = AcademicSession.objects.all().order_by(
        '-name'
    )

    semesters = Semester.objects.all().order_by(
        'name'
    )

    departments = Department.objects.select_related(
        'faculty'
    ).order_by(
        'name'
    )

    courses = Course.objects.select_related(
        'department',
        'semester'
    ).order_by(
        'code'
    )

    # VALIDATE FILTER VALUES
    if academic_session_id and not academic_sessions.filter(
        id=academic_session_id
    ).exists():
        academic_session_id = ''

    if semester_id and not semesters.filter(
        id=semester_id
    ).exists():
        semester_id = ''

    if department_id and not departments.filter(
        id=department_id
    ).exists():
        department_id = ''

    if course_id and not courses.filter(
        id=course_id
    ).exists():
        course_id = ''

    # CALCULATE ANALYTICS
    analytics = calculate_attendance_analytics(
        academic_session_id=academic_session_id or None,
        semester_id=semester_id or None,
        department_id=department_id or None,
        course_id=course_id or None,
    )

    # PAGE CONTEXT
    context = {
        'overall': analytics['overall'],
        'departmental_results': analytics['departmental_results'],

        'academic_sessions': academic_sessions,
        'semesters': semesters,
        'departments': departments,
        'courses': courses,

        'selected_academic_session': academic_session_id,
        'selected_semester': semester_id,
        'selected_department': department_id,
        'selected_course': course_id,
    }

    return render(
        request,
        'reports/attendance_analytics.html',
        context
    )

# ==========================================================
# INDIVIDUAL STUDENT ATTENDANCE REPORT
# ==========================================================

@login_required
def student_attendance_report(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    matric_number = request.GET.get(
        'matric_number', ''
    ).strip()

    student = None
    course_reports = []

    totals = {
        'total_sessions': 0,
        'total_attended': 0,
        'total_absent': 0,
        'total_present': 0,
        'total_late': 0,
        'attendance_percentage': 0,
    }

    if matric_number:

        student = get_student_by_matric_number(matric_number)

        if student:

            course_reports, totals = calculate_student_attendance(
                student
            )

        else:
            messages.error(
                request,
                'No student found with that matriculation number.'
            )

    context = {
        'student': student,
        'matric_number': matric_number,
        'course_reports': course_reports,
        **totals,
    }

    return render(
        request,
        'reports/student_attendance_report.html',
        context
    )


# ==========================================================
# EXPORT STUDENT ATTENDANCE REPORT AS PDF
# ==========================================================

@login_required
def export_student_attendance_pdf(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    matric_number = request.GET.get(
        'matric_number', ''
    ).strip()

    if not matric_number:
        messages.error(
            request,
            'Please provide a student matriculation number.'
        )
        return redirect('student_attendance_report')

    student = get_student_by_matric_number(matric_number)

    if not student:
        messages.error(
            request,
            'No student found with that matriculation number.'
        )
        return redirect('student_attendance_report')

    course_reports, totals = calculate_student_attendance(student)

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm
    )

    styles = getSampleStyleSheet()

    university_style = ParagraphStyle(
        'University',
        parent=styles['Title'],
        fontSize=18,
        leading=22,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#4A0D16')
    )

    subtitle_style = ParagraphStyle(
        'Subtitle',
        parent=styles['Normal'],
        fontSize=11,
        leading=15,
        alignment=TA_CENTER
    )

    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontSize=12,
        textColor=colors.HexColor('#4A0D16')
    )

    story = []

    story.append(
        Paragraph(
            'EL-Amin University, Minna',
            university_style
        )
    )

    story.append(
        Paragraph(
            'STUDENT ATTENDANCE REPORT',
            subtitle_style
        )
    )

    story.append(Spacer(1, 15))

    student_data = [
        [
            'Student Name',
            student.user.get_full_name() or student.user.email
        ],
        [
            'Matriculation Number',
            student.matric_number
        ],
        [
            'Department',
            str(student.department)
        ],
        [
            'Level',
            str(student.level)
        ],
    ]

    student_table = Table(
        student_data,
        colWidths=[45 * mm, 120 * mm]
    )

    student_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F5EDEE')),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#4A0D16')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))

    story.append(student_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Attendance Summary',
            heading_style
        )
    )

    summary_data = [
        [
            'Eligible Sessions',
            'Attended',
            'Present',
            'Late',
            'Absent',
            'Attendance'
        ],
        [
            totals['total_sessions'],
            totals['total_attended'],
            totals['total_present'],
            totals['total_late'],
            totals['total_absent'],
            f"{totals['attendance_percentage']:.2f}%"
        ]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[35 * mm] * 6
    )

    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#F5EDEE')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Course Attendance Breakdown',
            heading_style
        )
    )

    table_data = [[
        'Course Code',
        'Course Title',
        'Academic Session',
        'Sessions',
        'Attended',
        'Present',
        'Late',
        'Absent',
        'Percentage'
    ]]

    for report in course_reports:

        table_data.append([
            report['course'].code,
            report['course'].title,
            str(report['academic_session']),
            report['expected'],
            report['attended'],
            report['present'],
            report['late'],
            report['absent'],
            f"{report['percentage']:.2f}%"
        ])

    if not course_reports:
        table_data.append([
            '-',
            'No attendance records available',
            '-',
            0, 0, 0, 0, 0,
            '0%'
        ])

    course_table = Table(
        table_data,
        repeatRows=1,
        colWidths=[
            22 * mm, 48 * mm, 30 * mm,
            20 * mm, 20 * mm, 18 * mm,
            18 * mm, 18 * mm, 22 * mm
        ]
    )

    course_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('ALIGN', (3, 1), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))

    story.append(course_table)
    story.append(Spacer(1, 20))

    story.append(
        Paragraph(
            (
                'Report generated on: '
                f'{timezone.localtime(timezone.now()).strftime("%d %B %Y, %I:%M %p")}'
            ),
            styles['Normal']
        )
    )

    document.build(story)

    pdf = buffer.getvalue()
    buffer.close()

    response = HttpResponse(
        pdf,
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="Attendance_Report_{student.matric_number}.pdf"'
    )

    return response


# ==========================================================
# EXPORT STUDENT ATTENDANCE REPORT AS EXCEL
# ==========================================================

@login_required
def export_student_attendance_excel(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    matric_number = request.GET.get(
        'matric_number', ''
    ).strip()

    if not matric_number:
        messages.error(
            request,
            'Please provide a student matriculation number.'
        )
        return redirect('student_attendance_report')

    student = get_student_by_matric_number(matric_number)

    if not student:
        messages.error(
            request,
            'No student found with that matriculation number.'
        )
        return redirect('student_attendance_report')

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    course_reports, totals = calculate_student_attendance(student)

    workbook = Workbook()

    sheet = workbook.active
    sheet.title = 'Attendance Report'

    sheet.merge_cells('A1:I1')
    sheet['A1'] = 'EL-Amin University, Minna'
    sheet['A1'].font = Font(
        bold=True,
        size=16,
        color='FFFFFF'
    )
    sheet['A1'].fill = PatternFill(
        fill_type='solid',
        fgColor='4A0D16'
    )
    sheet['A1'].alignment = Alignment(horizontal='center')

    sheet.merge_cells('A2:I2')
    sheet['A2'] = 'STUDENT ATTENDANCE REPORT'
    sheet['A2'].font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )
    sheet['A2'].alignment = Alignment(horizontal='center')

    student_info = [
        ['Student Name', student.user.get_full_name() or student.user.email],
        ['Matriculation Number', student.matric_number],
        ['Department', str(student.department)],
        ['Level', str(student.level)],
    ]

    row = 4

    for label, value in student_info:

        sheet.cell(row=row, column=1, value=label)
        sheet.cell(row=row, column=2, value=value)

        sheet.cell(row=row, column=1).font = Font(bold=True)

        row += 1

    row += 1

    summary_headers = [
        'Eligible Sessions',
        'Attended',
        'Present',
        'Late',
        'Absent',
        'Attendance Percentage'
    ]

    for col, header in enumerate(summary_headers, start=1):

        cell = sheet.cell(
            row=row,
            column=col,
            value=header
        )

        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            fill_type='solid',
            fgColor='4A0D16'
        )
        cell.alignment = Alignment(horizontal='center')

    summary_values = [
        totals['total_sessions'],
        totals['total_attended'],
        totals['total_present'],
        totals['total_late'],
        totals['total_absent'],
        totals['attendance_percentage'] / 100
    ]

    for col, value in enumerate(summary_values, start=1):

        cell = sheet.cell(
            row=row + 1,
            column=col,
            value=value
        )

        cell.alignment = Alignment(horizontal='center')

        if col == 6:
            cell.number_format = '0.00%'

    row += 4

    sheet.merge_cells(
        start_row=row,
        start_column=1,
        end_row=row,
        end_column=9
    )

    heading = sheet.cell(
        row=row,
        column=1,
        value='COURSE ATTENDANCE BREAKDOWN'
    )

    heading.font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )

    row += 1

    headers = [
        'Course Code',
        'Course Title',
        'Academic Session',
        'Sessions',
        'Attended',
        'Present',
        'Late',
        'Absent',
        'Percentage'
    ]

    for col, header in enumerate(headers, start=1):

        cell = sheet.cell(
            row=row,
            column=col,
            value=header
        )

        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            fill_type='solid',
            fgColor='4A0D16'
        )
        cell.alignment = Alignment(horizontal='center')

    row += 1

    for report in course_reports:

        values = [
            report['course'].code,
            report['course'].title,
            str(report['academic_session']),
            report['expected'],
            report['attended'],
            report['present'],
            report['late'],
            report['absent'],
            report['percentage']
        ]

        for col, value in enumerate(values, start=1):

            cell = sheet.cell(
                row=row,
                column=col,
                value=value
            )

            cell.alignment = Alignment(
                vertical='center',
                wrap_text=True
            )

            if col == 9:
                cell.number_format = '0.00"%"'

        row += 1

    if not course_reports:

        sheet.cell(
            row=row,
            column=1,
            value='No attendance records available.'
        )

    column_widths = [
        18, 32, 20, 14, 14, 14, 14, 14, 16
    ]

    for col, width in enumerate(column_widths, start=1):

        sheet.column_dimensions[
            get_column_letter(col)
        ].width = width

    thin_border = Border(
        bottom=Side(
            style='thin',
            color='E8DADD'
        )
    )

    for row_cells in sheet.iter_rows():

        for cell in row_cells:
            cell.border = thin_border

    sheet.freeze_panes = 'A12'
    sheet.sheet_view.showGridLines = False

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
        f'attachment; filename="Attendance_Report_{student.matric_number}.xlsx"'
    )

    return response


# ==========================================================
# LECTURER ATTENDANCE REPORT
# ==========================================================

@login_required
def lecturer_attendance_report(request):

    if request.user.role != 'LECTURER':
        return redirect('dashboard')

    course_offerings = CourseOffering.objects.filter(
        lecturer__user=request.user
    ).select_related(
        'course',
        'academic_session',
        'course__department'
    ).order_by(
        'academic_session__name',
        'course__code'
    )

    course_reports = []
    total_completed_sessions = 0

    for offering in course_offerings:

        completed_sessions = AttendanceSession.objects.filter(
            course_offering=offering,
            session_status=AttendanceSession.Status.COMPLETED,
            session_date__lte=timezone.localdate()
        )

        total_sessions = completed_sessions.count()

        total_completed_sessions += total_sessions

        registrations = CourseRegistration.objects.filter(
            course_offering=offering,
            is_active=True
        ).select_related(
            'student',
            'student__user'
        )

        registered_students = registrations.count()

        records = AttendanceRecord.objects.filter(
            attendance_session__in=completed_sessions,
            student__in=registrations.values('student_id')
        )

        present = records.filter(
            status=AttendanceRecord.Status.PRESENT
        ).count()

        late = records.filter(
            status=AttendanceRecord.Status.LATE
        ).count()

        attended = present + late

        expected_attendance = total_sessions * registered_students

        absent = max(expected_attendance - attended, 0)

        percentage = (
            round((attended / expected_attendance) * 100, 2)
            if expected_attendance > 0 else 0
        )

        course_reports.append({
            'offering': offering,
            'course': offering.course,
            'academic_session': offering.academic_session,
            'total_sessions': total_sessions,
            'registered_students': registered_students,
            'expected_attendance': expected_attendance,
            'present': present,
            'late': late,
            'attended': attended,
            'absent': absent,
            'percentage': percentage,
        })

    context = {
        'course_reports': course_reports,
        'total_courses': len(course_reports),
        'total_completed_sessions': total_completed_sessions,
    }

    return render(
        request,
        'reports/lecturer_attendance_report.html',
        context
    )


# ==========================================================
# LECTURER COURSE ATTENDANCE DETAILS
# ==========================================================

@login_required
def lecturer_course_attendance_report(request, course_offering_id):

    if request.user.role != 'LECTURER':
        return redirect('dashboard')

    offering = get_object_or_404(
        CourseOffering.objects.select_related(
            'course',
            'academic_session',
            'lecturer__user'
        ),
        id=course_offering_id,
        lecturer__user=request.user
    )

    completed_sessions = AttendanceSession.objects.filter(
        course_offering=offering,
        session_status=AttendanceSession.Status.COMPLETED,
        session_date__lte=timezone.localdate()
    ).order_by(
        'session_date',
        'start_time'
    )

    registrations = list(
        CourseRegistration.objects.filter(
            course_offering=offering,
            is_active=True
        ).select_related(
            'student',
            'student__user'
        ).order_by(
            'student__matric_number'
        )
    )

    student_ids = [
        registration.student_id
        for registration in registrations
    ]

    session_reports = []

    total_present = 0
    total_late = 0
    total_absent = 0

    for session in completed_sessions:

        records = AttendanceRecord.objects.filter(
            attendance_session=session,
            student_id__in=student_ids
        ).select_related(
            'student',
            'student__user'
        )

        record_map = {
            record.student_id: record
            for record in records
        }

        student_records = []

        for registration in registrations:

            student = registration.student
            record = record_map.get(student.id)

            if record:
                status = record.status

                if status == AttendanceRecord.Status.PRESENT:
                    total_present += 1

                elif status == AttendanceRecord.Status.LATE:
                    total_late += 1

            else:
                status = 'ABSENT'
                total_absent += 1

            student_records.append({
                'student': student,
                'name': (
                    student.user.get_full_name()
                    or student.user.email
                ),
                'matric_number': student.matric_number,
                'status': status,
            })

        session_reports.append({
            'session': session,
            'student_records': student_records,
            'present': sum(
                1 for item in student_records
                if item['status'] == AttendanceRecord.Status.PRESENT
            ),
            'late': sum(
                1 for item in student_records
                if item['status'] == AttendanceRecord.Status.LATE
            ),
            'absent': sum(
                1 for item in student_records
                if item['status'] == 'ABSENT'
            ),
        })

    total_attended = total_present + total_late

    expected_attendance = (
        len(registrations) * len(session_reports)
    )

    attendance_percentage = (
        round(
            (total_attended / expected_attendance) * 100,
            2
        )
        if expected_attendance > 0 else 0
    )

    context = {
        'offering': offering,
        'course': offering.course,
        'academic_session': offering.academic_session,
        'session_reports': session_reports,
        'total_sessions': len(session_reports),
        'registered_students': len(registrations),
        'total_present': total_present,
        'total_late': total_late,
        'total_attended': total_attended,
        'total_absent': total_absent,
        'attendance_percentage': attendance_percentage,
    }

    return render(
        request,
        'reports/lecturer_course_attendance_report.html',
        context
    )


# ==========================================================
# LECTURER COURSE ATTENDANCE REPORT - PDF EXPORT
# ==========================================================

@login_required
def export_lecturer_course_attendance_pdf(request, course_offering_id):

    if request.user.role != 'LECTURER':
        return redirect('dashboard')

    offering = get_object_or_404(
        CourseOffering.objects.select_related(
            'course',
            'academic_session',
            'lecturer__user'
        ),
        id=course_offering_id,
        lecturer__user=request.user
    )

    registrations = list(
        CourseRegistration.objects.filter(
            course_offering=offering,
            is_active=True
        ).select_related(
            'student',
            'student__user'
        ).order_by('student__matric_number')
    )

    student_ids = [
        registration.student_id
        for registration in registrations
    ]

    sessions = AttendanceSession.objects.filter(
        course_offering=offering,
        session_status=AttendanceSession.Status.COMPLETED,
        session_date__lte=timezone.localdate()
    ).order_by('session_date', 'start_time')

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=10 * mm,
        leftMargin=10 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm
    )

    styles = getSampleStyleSheet()

    university_style = ParagraphStyle(
        'LecturerUniversity',
        parent=styles['Title'],
        fontSize=17,
        textColor=colors.HexColor('#4A0D16'),
        alignment=TA_CENTER
    )

    subtitle_style = ParagraphStyle(
        'LecturerSubtitle',
        parent=styles['Normal'],
        fontSize=11,
        alignment=TA_CENTER
    )

    heading_style = ParagraphStyle(
        'LecturerHeading',
        parent=styles['Heading2'],
        fontSize=11,
        textColor=colors.HexColor('#4A0D16')
    )

    story = []

    story.append(
        Paragraph(
            'EL-Amin University, Minna',
            university_style
        )
    )

    story.append(
        Paragraph(
            'LECTURER COURSE ATTENDANCE REPORT',
            subtitle_style
        )
    )

    story.append(Spacer(1, 12))

    course_information = [
        ['Course Code', offering.course.code],
        ['Course Title', offering.course.title],
        ['Academic Session', str(offering.academic_session)],
        ['Lecturer', (
            offering.lecturer.user.get_full_name()
            or offering.lecturer.user.email
        )],
        ['Registered Students', str(len(registrations))],
        ['Completed Sessions', str(sessions.count())],
    ]

    info_table = Table(
        course_information,
        colWidths=[45 * mm, 130 * mm]
    )

    info_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F5EDEE')),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#4A0D16')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))

    story.append(info_table)
    story.append(Spacer(1, 15))

    total_present = 0
    total_late = 0
    total_absent = 0

    session_data = []

    for session in sessions:

        records = AttendanceRecord.objects.filter(
            attendance_session=session,
            student_id__in=student_ids
        ).select_related(
            'student',
            'student__user'
        )

        record_map = {
            record.student_id: record
            for record in records
        }

        student_rows = []

        session_present = 0
        session_late = 0
        session_absent = 0

        for registration in registrations:

            student = registration.student
            record = record_map.get(student.id)

            if record:
                status = record.status
            else:
                status = 'ABSENT'

            if status == AttendanceRecord.Status.PRESENT:
                session_present += 1
            elif status == AttendanceRecord.Status.LATE:
                session_late += 1
            else:
                status = 'ABSENT'
                session_absent += 1

            student_rows.append([
                student.matric_number,
                student.user.get_full_name() or student.user.email,
                status
            ])

        total_present += session_present
        total_late += session_late
        total_absent += session_absent

        session_data.append({
            'session': session,
            'rows': student_rows,
            'present': session_present,
            'late': session_late,
            'absent': session_absent,
        })

    total_attended = total_present + total_late

    expected_attendance = (
        len(registrations) * len(session_data)
    )

    attendance_percentage = (
        round(
            (total_attended / expected_attendance) * 100,
            2
        )
        if expected_attendance > 0 else 0
    )

    story.append(
        Paragraph(
            'Overall Attendance Summary',
            heading_style
        )
    )

    summary_data = [
        [
            'Present',
            'Late',
            'Absent',
            'Total Attended',
            'Attendance Rate'
        ],
        [
            str(total_present),
            str(total_late),
            str(total_absent),
            str(total_attended),
            f'{attendance_percentage:.2f}%'
        ]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[35 * mm] * 5
    )

    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#F5EDEE')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Individual Student Attendance by Session',
            heading_style
        )
    )

    for index, item in enumerate(session_data, start=1):

        session = item['session']

        story.append(Spacer(1, 8))

        story.append(
            Paragraph(
                (
                    f'Session {index}: {session.title} '
                    f'({session.session_date})'
                ),
                heading_style
            )
        )

        story.append(
            Paragraph(
                (
                    f"Present: {item['present']} &nbsp;&nbsp; "
                    f"Late: {item['late']} &nbsp;&nbsp; "
                    f"Absent: {item['absent']}"
                ),
                styles['Normal']
            )
        )

        table_data = [
            [
                'S/N',
                'Matriculation Number',
                'Student Name',
                'Status'
            ]
        ]

        for number, student_row in enumerate(item['rows'], start=1):

            table_data.append([
                number,
                student_row[0],
                student_row[1],
                student_row[2]
            ])

        if not item['rows']:
            table_data.append([
                '-',
                '-',
                'No registered students',
                '-'
            ])

        attendance_table = Table(
            table_data,
            repeatRows=1,
            colWidths=[15 * mm, 45 * mm, 105 * mm, 30 * mm]
        )

        attendance_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))

        story.append(attendance_table)
        story.append(Spacer(1, 12))

    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            (
                'Report generated on: '
                f'{timezone.localtime(timezone.now()).strftime("%d %B %Y, %I:%M %p")}'
            ),
            styles['Normal']
        )
    )

    document.build(story)

    pdf = buffer.getvalue()
    buffer.close()

    response = HttpResponse(
        pdf,
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="Lecturer_Attendance_'
        f'{offering.course.code}.pdf"'
    )

    return response


# ==========================================================
# LECTURER COURSE ATTENDANCE REPORT - EXCEL EXPORT
# ==========================================================

@login_required
def export_lecturer_course_attendance_excel(request, course_offering_id):

    if request.user.role != 'LECTURER':
        return redirect('dashboard')

    offering = get_object_or_404(
        CourseOffering.objects.select_related(
            'course',
            'academic_session',
            'lecturer__user'
        ),
        id=course_offering_id,
        lecturer__user=request.user
    )

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    registrations = list(
        CourseRegistration.objects.filter(
            course_offering=offering,
            is_active=True
        ).select_related(
            'student',
            'student__user'
        ).order_by('student__matric_number')
    )

    student_ids = [
        registration.student_id
        for registration in registrations
    ]

    sessions = AttendanceSession.objects.filter(
        course_offering=offering,
        session_status=AttendanceSession.Status.COMPLETED,
        session_date__lte=timezone.localdate()
    ).order_by('session_date', 'start_time')

    workbook = Workbook()

    sheet = workbook.active
    sheet.title = 'Attendance Report'

    sheet.merge_cells('A1:E1')
    sheet['A1'] = 'EL-Amin University, Minna'
    sheet['A1'].font = Font(
        bold=True,
        size=16,
        color='FFFFFF'
    )
    sheet['A1'].fill = PatternFill(
        fill_type='solid',
        fgColor='4A0D16'
    )
    sheet['A1'].alignment = Alignment(horizontal='center')

    sheet.merge_cells('A2:E2')
    sheet['A2'] = 'LECTURER COURSE ATTENDANCE REPORT'
    sheet['A2'].font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )
    sheet['A2'].alignment = Alignment(horizontal='center')

    lecturer_name = (
        offering.lecturer.user.get_full_name()
        or offering.lecturer.user.email
    )

    information = [
        ['Course Code', offering.course.code],
        ['Course Title', offering.course.title],
        ['Academic Session', str(offering.academic_session)],
        ['Lecturer', lecturer_name],
        ['Registered Students', len(registrations)],
        ['Completed Sessions', sessions.count()],
    ]

    row = 4

    for label, value in information:

        sheet.cell(row=row, column=1, value=label)
        sheet.cell(row=row, column=2, value=value)

        sheet.cell(row=row, column=1).font = Font(bold=True)

        row += 1

    row += 1

    summary_heading = sheet.cell(
        row=row,
        column=1,
        value='OVERALL ATTENDANCE SUMMARY'
    )

    summary_heading.font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )

    row += 1

    summary_headers = [
        'Present',
        'Late',
        'Absent',
        'Total Attended',
        'Attendance Rate'
    ]

    for col, header in enumerate(summary_headers, start=1):

        cell = sheet.cell(row=row, column=col, value=header)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            fill_type='solid',
            fgColor='4A0D16'
        )
        cell.alignment = Alignment(horizontal='center')

    row += 1

    total_present = 0
    total_late = 0
    total_absent = 0

    session_data = []

    for session in sessions:

        records = AttendanceRecord.objects.filter(
            attendance_session=session,
            student_id__in=student_ids
        ).select_related(
            'student',
            'student__user'
        )

        record_map = {
            record.student_id: record
            for record in records
        }

        student_rows = []

        for registration in registrations:

            student = registration.student
            record = record_map.get(student.id)

            if record:
                status = record.status
            else:
                status = 'ABSENT'

            if status == AttendanceRecord.Status.PRESENT:
                total_present += 1
            elif status == AttendanceRecord.Status.LATE:
                total_late += 1
            else:
                status = 'ABSENT'
                total_absent += 1

            student_rows.append({
                'matric_number': student.matric_number,
                'name': (
                    student.user.get_full_name()
                    or student.user.email
                ),
                'status': status,
                'session': session,
            })

        session_data.extend(student_rows)

    total_attended = total_present + total_late

    expected_attendance = (
        len(registrations) * sessions.count()
    )

    attendance_percentage = (
        round(
            (total_attended / expected_attendance) * 100,
            2
        )
        if expected_attendance > 0 else 0
    )

    summary_values = [
        total_present,
        total_late,
        total_absent,
        total_attended,
        attendance_percentage / 100
    ]

    for col, value in enumerate(summary_values, start=1):

        cell = sheet.cell(row=row, column=col, value=value)
        cell.alignment = Alignment(horizontal='center')

        if col == 5:
            cell.number_format = '0.00%'

    row += 3

    sheet.merge_cells(
        start_row=row,
        start_column=1,
        end_row=row,
        end_column=5
    )

    detail_heading = sheet.cell(
        row=row,
        column=1,
        value='INDIVIDUAL STUDENT ATTENDANCE DETAILS'
    )

    detail_heading.font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )

    row += 1

    headers = [
        'Session Date',
        'Session Title',
        'Matriculation Number',
        'Student Name',
        'Attendance Status'
    ]

    for col, header in enumerate(headers, start=1):

        cell = sheet.cell(row=row, column=col, value=header)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            fill_type='solid',
            fgColor='4A0D16'
        )
        cell.alignment = Alignment(horizontal='center')

    row += 1

    for item in session_data:

        values = [
            item['session'].session_date,
            item['session'].title,
            item['matric_number'],
            item['name'],
            item['status']
        ]

        for col, value in enumerate(values, start=1):

            cell = sheet.cell(row=row, column=col, value=value)
            cell.alignment = Alignment(
                vertical='center',
                wrap_text=True
            )

            if col == 1:
                cell.number_format = 'DD-MMM-YYYY'

        row += 1

    if not session_data:

        sheet.cell(
            row=row,
            column=1,
            value='No completed session attendance records available.'
        )

    column_widths = [18, 28, 25, 35, 22]

    for col, width in enumerate(column_widths, start=1):

        sheet.column_dimensions[
            get_column_letter(col)
        ].width = width

    thin_border = Border(
        bottom=Side(
            style='thin',
            color='E8DADD'
        )
    )

    for row_cells in sheet.iter_rows():

        for cell in row_cells:
            cell.border = thin_border

    sheet.freeze_panes = 'A16'
    sheet.sheet_view.showGridLines = False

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
        f'attachment; filename="Lecturer_Attendance_'
        f'{offering.course.code}.xlsx"'
    )

    return response
# ==========================================================
# ADMINISTRATOR ATTENDANCE REPORT EXPORT HELPER
# ==========================================================

def get_admin_attendance_export_data(request):

    academic_session_id = request.GET.get(
        'academic_session', ''
    ).strip()

    semester_id = request.GET.get(
        'semester', ''
    ).strip()

    department_id = request.GET.get(
        'department', ''
    ).strip()

    course_id = request.GET.get(
        'course', ''
    ).strip()

    filters = {}

    academic_session = None
    semester = None
    department = None
    course = None

    if academic_session_id:

        academic_session = AcademicSession.objects.filter(
            id=academic_session_id
        ).first()

        if academic_session:
            filters['course_offering__academic_session_id'] = (
                academic_session.id
            )

    if semester_id:

        semester = Semester.objects.filter(
            id=semester_id
        ).first()

        if semester:
            filters['course_offering__course__semester_id'] = (
                semester.id
            )

    if department_id:

        department = Department.objects.filter(
            id=department_id
        ).first()

        if department:
            filters['course_offering__course__department_id'] = (
                department.id
            )

    if course_id:

        course = Course.objects.filter(
            id=course_id
        ).first()

        if course:
            filters['course_offering__course_id'] = course.id

    sessions = AttendanceSession.objects.filter(
        **filters
    ).select_related(
        'course_offering__course',
        'course_offering__course__department',
        'course_offering__course__semester',
        'course_offering__lecturer__user',
        'course_offering__academic_session'
    ).order_by(
        '-created_at'
    )

    completed_sessions = sessions.filter(
        session_status=AttendanceSession.Status.COMPLETED
    )

    open_sessions = sessions.filter(
        is_open=True,
        session_status=AttendanceSession.Status.SCHEDULED
    )

    cancelled_sessions = sessions.filter(
        session_status=AttendanceSession.Status.CANCELLED
    )

    attendance_records = AttendanceRecord.objects.filter(
        attendance_session__in=completed_sessions
    ).select_related(
        'student',
        'student__user',
        'attendance_session',
        'attendance_session__course_offering__course'
    ).order_by(
        'attendance_session__session_date',
        'student__matric_number'
    )

    summary = {
        'total_sessions': completed_sessions.count(),
        'open_sessions': open_sessions.count(),
        'closed_sessions': completed_sessions.count(),
        'cancelled_sessions': cancelled_sessions.count(),
        'total_records': attendance_records.count(),
        'present_records': attendance_records.filter(
            status=AttendanceRecord.Status.PRESENT
        ).count(),
        'late_records': attendance_records.filter(
            status=AttendanceRecord.Status.LATE
        ).count(),
    }

    session_data = []

    for session in sessions:

        records = attendance_records.filter(
            attendance_session=session
        )

        lecturer = session.course_offering.lecturer.user

        session_data.append({
            'session': session,
            'course': session.course_offering.course,
            'academic_session': (
                session.course_offering.academic_session
            ),
            'department': (
                session.course_offering.course.department
            ),
            'semester': (
                session.course_offering.course.semester
            ),
            'lecturer': (
                lecturer.get_full_name() or lecturer.email
            ),
            'total_records': records.count(),
            'present': records.filter(
                status=AttendanceRecord.Status.PRESENT
            ).count(),
            'late': records.filter(
                status=AttendanceRecord.Status.LATE
            ).count(),
        })

    selected_filters = {
        'Academic Session': (
            str(academic_session) if academic_session else 'All'
        ),
        'Semester': (
            str(semester) if semester else 'All'
        ),
        'Department': (
            str(department) if department else 'All'
        ),
        'Course': (
            f'{course.code} - {course.title}'
            if course else 'All'
        ),
    }

    return {
        'sessions': sessions,
        'completed_sessions': completed_sessions,
        'attendance_records': attendance_records,
        'session_data': session_data,
        'summary': summary,
        'selected_filters': selected_filters,
    }


# ==========================================================
# ADMINISTRATOR ATTENDANCE REPORT - PDF EXPORT
# ==========================================================

@login_required
def export_attendance_report_pdf(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    from xml.sax.saxutils import escape

    report = get_admin_attendance_export_data(request)

    summary = report['summary']

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=10 * mm,
        leftMargin=10 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm
    )

    styles = getSampleStyleSheet()

    university_style = ParagraphStyle(
        'AdminUniversity',
        parent=styles['Title'],
        fontSize=18,
        leading=22,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#4A0D16')
    )

    subtitle_style = ParagraphStyle(
        'AdminSubtitle',
        parent=styles['Normal'],
        fontSize=11,
        leading=15,
        alignment=TA_CENTER
    )

    heading_style = ParagraphStyle(
        'AdminHeading',
        parent=styles['Heading2'],
        fontSize=11,
        textColor=colors.HexColor('#4A0D16')
    )

    cell_style = ParagraphStyle(
        'AdminCell',
        parent=styles['Normal'],
        fontSize=7,
        leading=9
    )

    story = []

    story.append(
        Paragraph(
            'EL-Amin University, Minna',
            university_style
        )
    )

    story.append(
        Paragraph(
            'ADMINISTRATIVE ATTENDANCE REPORT',
            subtitle_style
        )
    )

    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Applied Report Filters',
            heading_style
        )
    )

    filter_data = [
        ['Filter', 'Selected Value'],
    ]

    for label, value in report['selected_filters'].items():
        filter_data.append([label, escape(value)])

    filter_table = Table(
        filter_data,
        colWidths=[45 * mm, 120 * mm]
    )

    filter_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('BACKGROUND', (0, 1), (0, -1), colors.HexColor('#F5EDEE')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))

    story.append(filter_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Attendance Summary',
            heading_style
        )
    )

    summary_data = [
        [
            'Completed',
            'Open',
            'Cancelled',
            'Records',
            'Present',
            'Late'
        ],
        [
            summary['total_sessions'],
            summary['open_sessions'],
            summary['cancelled_sessions'],
            summary['total_records'],
            summary['present_records'],
            summary['late_records'],
        ]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[35 * mm] * 6
    )

    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#F5EDEE')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Attendance Sessions',
            heading_style
        )
    )

    session_table_data = [[
        'Course',
        'Course Title',
        'Session Title',
        'Department',
        'Lecturer',
        'Academic Session',
        'Date',
        'Status',
        'Records',
        'Present',
        'Late'
    ]]

    for item in report['session_data']:

        session = item['session']

        session_table_data.append([
            escape(str(item['course'].code)),
            Paragraph(
                escape(str(item['course'].title)),
                cell_style
            ),
            Paragraph(
                escape(str(session.title)),
                cell_style
            ),
            Paragraph(
                escape(str(item['department'])),
                cell_style
            ),
            Paragraph(
                escape(str(item['lecturer'])),
                cell_style
            ),
            escape(str(item['academic_session'])),
            str(session.session_date),
            str(session.session_status),
            item['total_records'],
            item['present'],
            item['late'],
        ])

    if not report['session_data']:

        session_table_data.append([
            '-',
            'No attendance sessions found',
            '-',
            '-',
            '-',
            '-',
            '-',
            '-',
            0,
            0,
            0
        ])

    session_table = Table(
        session_table_data,
        repeatRows=1,
        colWidths=[
            19 * mm,
            35 * mm,
            35 * mm,
            30 * mm,
            32 * mm,
            25 * mm,
            22 * mm,
            20 * mm,
            15 * mm,
            15 * mm,
            15 * mm
        ]
    )

    session_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (8, 1), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))

    story.append(session_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            'Individual Attendance Records',
            heading_style
        )
    )

    record_table_data = [[
        'Date',
        'Course',
        'Session',
        'Matriculation Number',
        'Student Name',
        'Status'
    ]]

    for record in report['attendance_records']:

        student = record.student

        record_table_data.append([
            str(record.attendance_session.session_date),
            escape(str(
                record.attendance_session.course_offering.course.code
            )),
            Paragraph(
                escape(str(record.attendance_session.title)),
                cell_style
            ),
            escape(str(student.matric_number)),
            Paragraph(
                escape(
                    student.user.get_full_name()
                    or student.user.email
                ),
                cell_style
            ),
            str(record.status),
        ])

    if not report['attendance_records'].exists():

        record_table_data.append([
            '-', '-', '-', '-',
            'No individual attendance records available',
            '-'
        ])

    record_table = Table(
        record_table_data,
        repeatRows=1,
        colWidths=[
            25 * mm,
            25 * mm,
            40 * mm,
            40 * mm,
            75 * mm,
            25 * mm
        ]
    )

    record_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A0D16')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E8DADD')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))

    story.append(record_table)
    story.append(Spacer(1, 15))

    story.append(
        Paragraph(
            (
                'Report generated on: '
                f'{timezone.localtime(timezone.now()).strftime("%d %B %Y, %I:%M %p")}'
            ),
            styles['Normal']
        )
    )

    document.build(story)

    pdf = buffer.getvalue()
    buffer.close()

    response = HttpResponse(
        pdf,
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        'attachment; filename="Administrator_Attendance_Report.pdf"'
    )

    return response


# ==========================================================
# ADMINISTRATOR ATTENDANCE REPORT - EXCEL EXPORT
# ==========================================================

@login_required
def export_attendance_report_excel(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    report = get_admin_attendance_export_data(request)

    summary = report['summary']

    workbook = Workbook()

    # ------------------------------------------------------
    # SUMMARY WORKSHEET
    # ------------------------------------------------------

    sheet = workbook.active
    sheet.title = 'Report Summary'

    sheet.merge_cells('A1:F1')
    sheet['A1'] = 'EL-Amin University, Minna'
    sheet['A1'].font = Font(
        bold=True,
        size=16,
        color='FFFFFF'
    )
    sheet['A1'].fill = PatternFill(
        fill_type='solid',
        fgColor='4A0D16'
    )
    sheet['A1'].alignment = Alignment(horizontal='center')

    sheet.merge_cells('A2:F2')
    sheet['A2'] = 'ADMINISTRATIVE ATTENDANCE REPORT'
    sheet['A2'].font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )
    sheet['A2'].alignment = Alignment(horizontal='center')

    sheet['A4'] = 'APPLIED REPORT FILTERS'
    sheet['A4'].font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )

    row = 5

    for label, value in report['selected_filters'].items():

        sheet.cell(row=row, column=1, value=label)
        sheet.cell(row=row, column=2, value=value)

        sheet.cell(row=row, column=1).font = Font(bold=True)

        row += 1

    row += 1

    sheet.cell(
        row=row,
        column=1,
        value='ATTENDANCE SUMMARY'
    ).font = Font(
        bold=True,
        size=12,
        color='4A0D16'
    )

    row += 1

    summary_headers = [
        'Completed Sessions',
        'Open Sessions',
        'Cancelled Sessions',
        'Total Records',
        'Present Records',
        'Late Records'
    ]

    for col, header in enumerate(summary_headers, start=1):

        cell = sheet.cell(
            row=row,
            column=col,
            value=header
        )

        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            fill_type='solid',
            fgColor='4A0D16'
        )
        cell.alignment = Alignment(
            horizontal='center',
            vertical='center',
            wrap_text=True
        )

    summary_values = [
        summary['total_sessions'],
        summary['open_sessions'],
        summary['cancelled_sessions'],
        summary['total_records'],
        summary['present_records'],
        summary['late_records']
    ]

    for col, value in enumerate(summary_values, start=1):

        cell = sheet.cell(
            row=row + 1,
            column=col,
            value=value
        )

        cell.alignment = Alignment(horizontal='center')

    sheet.column_dimensions['A'].width = 25
    sheet.column_dimensions['B'].width = 35

    for col in range(3, 7):
        sheet.column_dimensions[
            get_column_letter(col)
        ].width = 22

    # ------------------------------------------------------
    # ATTENDANCE SESSIONS WORKSHEET
    # ------------------------------------------------------

    sessions_sheet = workbook.create_sheet(
        title='Attendance Sessions'
    )

    sessions_headers = [
        'Course Code',
        'Course Title',
        'Session Title',
        'Department',
        'Semester',
        'Lecturer',
        'Academic Session',
        'Session Date',
        'Session Status',
        'Open',
        'Total Records',
        'Present',
        'Late'
    ]

    sessions_sheet.append(sessions_headers)

    for item in report['session_data']:

        session = item['session']

        sessions_sheet.append([
            item['course'].code,
            item['course'].title,
            session.title,
            str(item['department']),
            str(item['semester']),
            item['lecturer'],
            str(item['academic_session']),
            session.session_date,
            session.session_status,
            'Yes' if session.is_open else 'No',
            item['total_records'],
            item['present'],
            item['late']
        ])

    # ------------------------------------------------------
    # INDIVIDUAL ATTENDANCE RECORDS WORKSHEET
    # ------------------------------------------------------

    records_sheet = workbook.create_sheet(
        title='Individual Records'
    )

    records_headers = [
        'Session Date',
        'Course Code',
        'Course Title',
        'Session Title',
        'Matriculation Number',
        'Student Name',
        'Attendance Status'
    ]

    records_sheet.append(records_headers)

    for record in report['attendance_records']:

        student = record.student

        course = (
            record.attendance_session.course_offering.course
        )

        records_sheet.append([
            record.attendance_session.session_date,
            course.code,
            course.title,
            record.attendance_session.title,
            student.matric_number,
            (
                student.user.get_full_name()
                or student.user.email
            ),
            record.status
        ])

    # ------------------------------------------------------
    # WORKSHEET FORMATTING
    # ------------------------------------------------------

    header_fill = PatternFill(
        fill_type='solid',
        fgColor='4A0D16'
    )

    header_font = Font(
        bold=True,
        color='FFFFFF'
    )

    thin_border = Border(
        bottom=Side(
            style='thin',
            color='E8DADD'
        )
    )

    for worksheet in [
        sheet,
        sessions_sheet,
        records_sheet
    ]:

        worksheet.sheet_view.showGridLines = False

        for cell in worksheet[1]:

            if worksheet != sheet:

                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = Alignment(
                    horizontal='center',
                    vertical='center',
                    wrap_text=True
                )

        for row_cells in worksheet.iter_rows():

            for cell in row_cells:

                cell.border = thin_border

                if worksheet != sheet:
                    cell.alignment = Alignment(
                        vertical='center',
                        wrap_text=True
                    )

        worksheet.freeze_panes = 'A2'

        if worksheet != sheet:
            worksheet.auto_filter.ref = (
                worksheet.dimensions
            )

    session_widths = [
        16, 30, 28, 25, 15, 28, 18,
        18, 18, 12, 16, 12, 12
    ]

    for col, width in enumerate(session_widths, start=1):

        sessions_sheet.column_dimensions[
            get_column_letter(col)
        ].width = width

    record_widths = [
        18, 16, 30, 28, 25, 30, 20
    ]

    for col, width in enumerate(record_widths, start=1):

        records_sheet.column_dimensions[
            get_column_letter(col)
        ].width = width

    for worksheet in [sessions_sheet, records_sheet]:

        for row_cells in worksheet.iter_rows(min_row=2):

            for cell in row_cells:

                if cell.column == 8 and worksheet == sessions_sheet:
                    cell.number_format = 'DD-MMM-YYYY'

                if cell.column == 1 and worksheet == records_sheet:
                    cell.number_format = 'DD-MMM-YYYY'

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
        'attachment; filename="Administrator_Attendance_Report.xlsx"'
    )

    return response