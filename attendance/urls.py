
from django.urls import path
from . import views
from . import record_views

urlpatterns = [

    # ATTENDANCE SESSION MANAGEMENT
    path(
        'create/',
        views.create_attendance_session,
        name='create_attendance_session'
    ),

    path(
        'sessions/',
        views.attendance_session_list,
        name='attendance_session_list'
    ),

    path(
        'sessions/<int:session_id>/toggle/',
        views.toggle_attendance_session,
        name='toggle_attendance_session'
    ),

    path(
        'sessions/<int:session_id>/qr/',
        views.attendance_session_qr,
        name='attendance_session_qr'
    ),

    # STUDENT ATTENDANCE
    path(
        'mark/<uuid:token>/',
        views.mark_attendance,
        name='mark_attendance'
    ),

    # ATTENDANCE RECORDS
    path(
        'records/',
        record_views.attendance_records,
        name='attendance_records'
    ),
path(
    'sessions/<int:session_id>/update-status/',
    views.update_attendance_session_status,
    name='update_attendance_session_status'
),
    
]
