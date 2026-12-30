
from django.urls import path
from . import views

urlpatterns = [
    path(
        'attendance/',
        views.attendance_report,
        name='attendance_report'
    ),

    path(
        'students/',
        views.student_attendance_report,
        name='student_attendance_report'
    ),

    path(
        'students/export-pdf/',
        views.export_student_attendance_pdf,
        name='export_student_attendance_pdf'
    ),
]
