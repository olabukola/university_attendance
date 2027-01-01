
from django.urls import path
from . import views
from . import bulk_upload_views
from . import bulk_lecturer_upload_views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('logout/', views.logout_view, name='logout'),

    path(
        'change-password/',
        views.force_password_change,
        name='force_password_change'
    ),

    # BULK STUDENT UPLOAD
    path(
        'bulk-student-upload/',
        bulk_upload_views.bulk_student_upload,
        name='bulk_student_upload'
    ),

    path(
        'bulk-student-upload/template/',
        bulk_upload_views.download_student_template,
        name='download_student_template'
    ),

    # STUDENT MANAGEMENT
    path(
        'students/',
        views.student_management,
        name='student_management'
    ),

    path(
        'students/add/',
        views.add_student,
        name='add_student'
    ),

    path(
        'students/<int:student_id>/edit/',
        views.edit_student,
        name='edit_student'
    ),

    # LECTURER MANAGEMENT
    path(
        'lecturers/add/',
        views.add_lecturer,
        name='add_lecturer'
    ),

    path(
        'lecturers/',
        views.lecturer_management,
        name='lecturer_management'
    ),

    # BULK LECTURER UPLOAD
    path(
        'bulk-lecturer-upload/',
        bulk_lecturer_upload_views.bulk_lecturer_upload,
        name='bulk_lecturer_upload'
    ),

    path(
        'bulk-lecturer-upload/template/',
        bulk_lecturer_upload_views.download_lecturer_template,
        name='download_lecturer_template'
    ),
]
