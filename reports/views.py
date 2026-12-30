
from io import BytesIO

from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import HttpResponse
from django.urls import reverse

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
from academics.models import CourseRegistration


@login_required
def attendance_report(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    context = {
        'total_sessions': AttendanceSession.objects.count(),

        'open_sessions': AttendanceSession.objects.filter(
            is_open=True
        ).count(),

        'closed_sessions': AttendanceSession.objects.filter(
            is_open=False
        ).count(),

        'total_records': AttendanceRecord.objects.count(),

        'present_records': AttendanceRecord.objects.filter(
            status='PRESENT'
        ).count(),

        'late_records': AttendanceRecord.objects.filter(
            status='LATE'
        ).count(),

        'recent_sessions': AttendanceSession.objects.select_related(
            'course_offering__course',
            'course_offering__lecturer__user',
            'course_offering__academic_session'
        ).order_by('-created_at')[:10],
    }

    return render(
        request,
        'reports/attendance_report.html',
        context
    )


@login_required
def student_attendance_report(request):

    if request.user.role != 'ADMIN':
        return redirect('dashboard')

    matric_number = request.GET.get(
        'matric_number', ''
    ).strip()

    student = None
    course_reports = []

    total_sessions = 0
    total_attended = 0
    total_absent = 0
    total_present = 0
    total_late = 0
    attendance_percentage = 0

    if matric_number:

        try:
            student = StudentProfile.objects.select_related(
                'user',
                'department'
            ).get(matric_number=matric_number)

        except StudentProfile.DoesNotExist:
            messages.error(
                request,
                'No student found with that matriculation number.'
            )

        if student:

            now = timezone.now()

            registrations = CourseRegistration.objects.filter(
                student=student
            ).select_related(
                'course_offering__course',
                'course_offering__academic_session'
            )

            for registration in registrations:

                course_offering = registration.course_offering

                sessions = AttendanceSession.objects.filter(
                    course_offering=course_offering,
                    start_time__lte=now,
                    is_open=False
                )

                expected = sessions.count()

                records = AttendanceRecord.objects.filter(
                    attendance_session__in=sessions,
                    student=student
                )

                attended = records.count()

                present = records.filter(
                    status='PRESENT'
                ).count()

                late = records.filter(
                    status='LATE'
                ).count()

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

                total_sessions += expected
                total_attended += attended
                total_absent += absent
                total_present += present
                total_late += late

            attendance_percentage = (
                round((total_attended / total_sessions) * 100, 2)
                if total_sessions > 0 else 0
            )

    context = {
        'student': student,
        'matric_number': matric_number,
        'course_reports': course_reports,
        'total_sessions': total_sessions,
        'total_attended': total_attended,
        'total_absent': total_absent,
        'total_present': total_present,
        'total_late': total_late,
        'attendance_percentage': attendance_percentage,
    }

    return render(
        request,
        'reports/student_attendance_report.html',
        context
    )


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

    try:
        student = StudentProfile.objects.select_related(
            'user',
            'department'
        ).get(matric_number=matric_number)

    except StudentProfile.DoesNotExist:
        messages.error(
            request,
            'No student found with that matriculation number.'
        )
        return redirect('student_attendance_report')

    now = timezone.now()

    registrations = CourseRegistration.objects.filter(
        student=student
    ).select_related(
        'course_offering__course',
        'course_offering__academic_session'
    )

    course_reports = []

    total_sessions = 0
    total_attended = 0
    total_absent = 0
    total_present = 0
    total_late = 0

    for registration in registrations:

        course_offering = registration.course_offering

        sessions = AttendanceSession.objects.filter(
            course_offering=course_offering,
            start_time__lte=now,
            is_open=False
        )

        expected = sessions.count()

        records = AttendanceRecord.objects.filter(
            attendance_session__in=sessions,
            student=student
        )

        attended = records.count()
        present = records.filter(status='PRESENT').count()
        late = records.filter(status='LATE').count()
        absent = max(expected - attended, 0)

        percentage = (
            round((attended / expected) * 100, 2)
            if expected > 0 else 0
        )

        course_reports.append([
            course_offering.course.code,
            course_offering.course.title,
            str(course_offering.academic_session),
            expected,
            attended,
            present,
            late,
            absent,
            f'{percentage:.2f}%'
        ])

        total_sessions += expected
        total_attended += attended
        total_present += present
        total_late += late
        total_absent += absent

    attendance_percentage = (
        round((total_attended / total_sessions) * 100, 2)
        if total_sessions > 0 else 0
    )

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
        ['Student Name', student.user.get_full_name() or student.user.email],
        ['Matriculation Number', student.matric_number],
        ['Department', str(student.department)],
        ['Level', str(student.level)],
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
        ['Eligible Sessions', 'Attended', 'Present', 'Late', 'Absent', 'Attendance'],
        [
            total_sessions,
            total_attended,
            total_present,
            total_late,
            total_absent,
            f'{attendance_percentage:.2f}%'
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

    table_data.extend(course_reports)

    if not course_reports:
        table_data.append([
            '-', 'No attendance records available',
            '-', 0, 0, 0, 0, 0, '0%'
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
            f'Report generated on: {timezone.localtime(timezone.now()).strftime("%d %B %Y, %I:%M %p")}',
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

    try:
        student = StudentProfile.objects.select_related(
            'user',
            'department'
        ).get(matric_number=matric_number)

    except StudentProfile.DoesNotExist:
        messages.error(
            request,
            'No student found with that matriculation number.'
        )
        return redirect('student_attendance_report')

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    now = timezone.now()

    registrations = CourseRegistration.objects.filter(
        student=student
    ).select_related(
        'course_offering__course',
        'course_offering__academic_session'
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Attendance Report'

    # University Heading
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

    # Student Information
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

    # Attendance Summary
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
        cell = sheet.cell(row=row, column=col, value=header)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            fill_type='solid',
            fgColor='4A0D16'
        )
        cell.alignment = Alignment(horizontal='center')

    total_sessions = 0
    total_attended = 0
    total_present = 0
    total_late = 0
    total_absent = 0

    course_reports = []

    for registration in registrations:

        course_offering = registration.course_offering

        sessions = AttendanceSession.objects.filter(
            course_offering=course_offering,
            start_time__lte=now,
            is_open=False
        )

        expected = sessions.count()

        records = AttendanceRecord.objects.filter(
            attendance_session__in=sessions,
            student=student
        )

        attended = records.count()
        present = records.filter(status='PRESENT').count()
        late = records.filter(status='LATE').count()
        absent = max(expected - attended, 0)

        percentage = (
            round((attended / expected) * 100, 2)
            if expected > 0 else 0
        )

        course_reports.append([
            course_offering.course.code,
            course_offering.course.title,
            str(course_offering.academic_session),
            expected,
            attended,
            present,
            late,
            absent,
            percentage
        ])

        total_sessions += expected
        total_attended += attended
        total_present += present
        total_late += late
        total_absent += absent

    attendance_percentage = (
        round((total_attended / total_sessions) * 100, 2)
        if total_sessions > 0 else 0
    )

    summary_values = [
        total_sessions,
        total_attended,
        total_present,
        total_late,
        total_absent,
        attendance_percentage / 100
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

    # Course Attendance Breakdown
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

        for col, value in enumerate(report, start=1):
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

    # Formatting
    column_widths = [18, 32, 20, 14, 14, 14, 14, 14, 16]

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

    # Save Excel file to memory
    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="Attendance_Report_{student.matric_number}.xlsx"'
    )

    return response