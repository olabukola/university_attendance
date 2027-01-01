from django.urls import path
from . import views

urlpatterns = [

    # GENERAL ADMINISTRATOR ATTENDANCE REPORT
    path(
        'attendance/',
        views.attendance_report,
        name='attendance_report'
    ),

    # ADMINISTRATOR ATTENDANCE REPORT EXPORTS
    path(
        'attendance/export-pdf/',
        views.export_attendance_report_pdf,
        name='export_attendance_report_pdf'
    ),
    path(
        'attendance/export-excel/',
        views.export_attendance_report_excel,
        name='export_attendance_report_excel'
    ),

    # INDIVIDUAL STUDENT ATTENDANCE REPORT
    path(
        'students/',
        views.student_attendance_report,
        name='student_attendance_report'
    ),

    # STUDENT REPORT EXPORTS
    path(
        'students/export-pdf/',
        views.export_student_attendance_pdf,
        name='export_student_attendance_pdf'
    ),
    path(
        'students/export-excel/',
        views.export_student_attendance_excel,
        name='export_student_attendance_excel'
    ),

    # LECTURER ATTENDANCE REPORT
    path(
        'lecturer/',
        views.lecturer_attendance_report,
        name='lecturer_attendance_report'
    ),

    # LECTURER COURSE ATTENDANCE DETAILS
    path(
        'lecturer/course/<int:course_offering_id>/',
        views.lecturer_course_attendance_report,
        name='lecturer_course_attendance_report'
    ),

    # LECTURER COURSE PDF EXPORT
    path(
        'lecturer/course/<int:course_offering_id>/export-pdf/',
        views.export_lecturer_course_attendance_pdf,
        name='export_lecturer_course_attendance_pdf'
    ),

    # LECTURER COURSE EXCEL EXPORT
    path(
        'lecturer/course/<int:course_offering_id>/export-excel/',
        views.export_lecturer_course_attendance_excel,
        name='export_lecturer_course_attendance_excel'
    ),
    # ADMINISTRATOR ATTENDANCE ANALYTICS
    path(
        'attendance/analytics/',
        views.attendance_analytics,
        name='attendance_analytics'
    ),
]