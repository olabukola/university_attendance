
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, StudentProfile, LecturerProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    model = User

    ordering = ('email',)

    list_display = (
        'email',
        'first_name',
        'last_name',
        'role',
        'is_staff',
        'is_active',
    )

    list_filter = (
        'role',
        'is_staff',
        'is_active',
    )

    search_fields = (
        'email',
        'first_name',
        'last_name',
    )

    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal Information', {
            'fields': ('first_name', 'last_name', 'phone_number')
        }),
        ('Role and Permissions', {
            'fields': (
                'role',
                'is_active',
                'is_staff',
                'is_superuser',
                'groups',
                'user_permissions',
            )
        }),
        ('Important Dates', {
            'fields': ('last_login', 'date_joined')
        }),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': (
                'email',
                'role',
                'password1',
                'password2',
                'is_staff',
                'is_active',
            ),
        }),
    )


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):

    list_display = (
        'matric_number',
        'user',
        'department',
        'level',
    )

    list_filter = ('department', 'level')

    search_fields = (
        'matric_number',
        'user__email',
        'user__first_name',
        'user__last_name',
    )


@admin.register(LecturerProfile)
class LecturerProfileAdmin(admin.ModelAdmin):

    list_display = (
        'staff_id',
        'user',
        'department',
    )

    list_filter = ('department',)

    search_fields = (
        'staff_id',
        'user__email',
        'user__first_name',
        'user__last_name',
    )
