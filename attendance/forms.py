
from django import forms
from django.utils import timezone

from academics.models import CourseOffering
from .models import AttendanceSession


class AttendanceSessionForm(forms.ModelForm):

    class Meta:
        model = AttendanceSession

        fields = [
            'course_offering',
            'title',
            'session_date',
            'start_time',
            'end_time',
            'qr_expires_at',
        ]

        widgets = {
            'session_date': forms.DateInput(
                attrs={'type': 'date'}
            ),

            'start_time': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local'}
            ),

            'end_time': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local'}
            ),

            'qr_expires_at': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local'}
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        for field_name in [
            'start_time',
            'end_time',
            'qr_expires_at'
        ]:
            self.fields[field_name].input_formats = [
                '%Y-%m-%dT%H:%M'
            ]

        if user and user.role == 'LECTURER':
            self.fields['course_offering'].queryset = (
                CourseOffering.objects.filter(
                    lecturer__user=user,
                    is_active=True
                ).select_related(
                    'course',
                    'academic_session'
                )
            )

        elif user and user.role == 'ADMIN':
            self.fields['course_offering'].queryset = (
                CourseOffering.objects.filter(
                    is_active=True
                ).select_related(
                    'course',
                    'academic_session'
                )
            )

        else:
            self.fields['course_offering'].queryset = (
                CourseOffering.objects.none()
            )

    def clean_start_time(self):
        value = self.cleaned_data['start_time']

        if timezone.is_naive(value):
            value = timezone.make_aware(
                value,
                timezone.get_current_timezone()
            )

        return value

    def clean_end_time(self):
        value = self.cleaned_data['end_time']

        if timezone.is_naive(value):
            value = timezone.make_aware(
                value,
                timezone.get_current_timezone()
            )

        return value

    def clean_qr_expires_at(self):
        value = self.cleaned_data.get('qr_expires_at')

        if value and timezone.is_naive(value):
            value = timezone.make_aware(
                value,
                timezone.get_current_timezone()
            )

        return value

    def clean(self):
        cleaned_data = super().clean()

        start = cleaned_data.get('start_time')
        end = cleaned_data.get('end_time')

        if start and end and end <= start:
            self.add_error(
                'end_time',
                'End time must be later than start time.'
            )

        return cleaned_data
