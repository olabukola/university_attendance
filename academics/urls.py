
from django.urls import path
from . import views
from . import bulk_course_upload_views
from . import bulk_course_registration_views
from . import course_allocation_views
from . import production_restore_views

urlpatterns = [

    # COURSE POOL MANAGEMENT
    path(
        'course-pool/',
        views.course_pool,
        name='course_pool'
    ),

    path(
        'courses/add/',
        views.add_course,
        name='add_course'
    ),

    # BULK COURSE UPLOAD
    path(
        'bulk-course-upload/',
        bulk_course_upload_views.bulk_course_upload,
        name='bulk_course_upload'
    ),

    path(
        'bulk-course-upload/template/',
        bulk_course_upload_views.download_course_template,
        name='download_course_template'
    ),

    # COURSE REGISTRATION MANAGEMENT
    path(
        'course-registration/',
        views.course_registration_management,
        name='course_registration_management'
    ),

    path(
        'course-registration/individual/',
        views.individual_course_registration,
        name='individual_course_registration'
    ),

    path(
        'course-registration/bulk/',
        bulk_course_registration_views.bulk_course_registration,
        name='bulk_course_registration'
    ),

    path(
        'course-registration/deregister/',
        views.course_deregistration,
        name='course_deregistration'
    ),

    # COURSE REGISTRATION REPORT
    path(
        'course-registration/report/',
        views.course_registration_report,
        name='course_registration_report'
    ),

    # COURSE ALLOCATION
    path(
        'course-allocation/',
        course_allocation_views.course_allocation_management,
        name='course_allocation_management'
    ),

    path(
        'courses/<int:course_id>/edit/',
        views.edit_course,
        name='edit_course'
    ),

    path(
        'courses/<int:course_id>/delete/',
        views.delete_course,
        name='delete_course'
    ),

    # TEMPORARY PRODUCTION DATABASE DIAGNOSTIC
    path(
        'diagnostic/academic-records/',
        views.production_academic_diagnostic,
        name='production_academic_diagnostic'
    ),

    # TEMPORARY PRODUCTION ACADEMIC RESTORATION
    path(
        'restore/academic-records/',
        production_restore_views.restore_production_academic_records,
        name='restore_production_academic_records'
    ),
]
