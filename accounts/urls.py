
from django.urls import path
from . import views
from . import bulk_upload_views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('logout/', views.logout_view, name='logout'),

    path(
        'change-password/',
        views.force_password_change,
        name='force_password_change'
    ),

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
]
