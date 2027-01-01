
from django.core.management.base import BaseCommand
from academics.models import Faculty, Department


class Command(BaseCommand):
    help = "Read-only inspection of faculty and department records"

    def handle(self, *args, **options):

        faculties = Faculty.objects.all().order_by("name")
        departments = Department.objects.select_related(
            "faculty"
        ).order_by("faculty__name", "name")

        self.stdout.write("\nFACULTY AND DEPARTMENT INSPECTION")
        self.stdout.write("=" * 45)

        self.stdout.write(
            f"\nTotal faculties: {faculties.count()}"
        )

        for faculty in faculties:
            self.stdout.write(
                f"ID: {faculty.id} | "
                f"Name: {faculty.name} | "
                f"Code: {faculty.code}"
            )

        self.stdout.write(
            f"\nTotal departments: {departments.count()}"
        )

        for department in departments:
            self.stdout.write(
                f"ID: {department.id} | "
                f"Department: {department.name} | "
                f"Code: {department.code} | "
                f"Faculty: {department.faculty.name}"
            )

        self.stdout.write("\nInspection completed.")
        self.stdout.write("No database records were modified.")
