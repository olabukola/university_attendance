
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render

from .models import Faculty, Department


FACULTY_DATA = [
    {
        "name": "Faculty of Natural and Applied Sciences",
        "code": "NAS",
        "departments": [
            ("Biochemistry", "BCH"),
            ("Biotechnology", "BTG"),
            ("Computer Science", "CSC"),
            ("Cyber Security", "CYB"),
            ("Data Science and Analytics", "DTS"),
            ("Industrial Chemistry", "ICH"),
            ("Microbiology", "MCB"),
            ("Physics and Electronics", "PHY"),
            ("Software Engineering", "SEN"),
        ],
    },
    {
        "name": "Faculty of Management and Social Sciences",
        "code": "MSS",
        "departments": [
            ("Accounting", "ACC"),
            ("Business Management", "BUA"),
            ("Criminology and Security Studies", "CSS"),
            ("Economics and Developmental Studies", "ECO"),
            ("International Relations and Diplomacy", "IRD"),
            ("Mass Communication", "MCM"),
            ("Political Science", "POL"),
        ],
    },
    {
        "name": "Faculty of Law",
        "code": "LAW",
        "departments": [
            ("Law", "LLB"),
        ],
    },
    {
        "name": "Faculty of Health and Applied Sciences",
        "code": "HAS",
        "departments": [
            ("Nursing Science", "NSC"),
            ("Medical Laboratory Science", "BMLS"),
        ],
    },
]


@login_required
def restore_production_academic_records(request):

    if request.user.role != "ADMIN" or not request.user.is_superuser:
        messages.error(
            request,
            "You are not authorised to access this page."
        )
        return redirect("dashboard")

    context = {
        "total_faculties": Faculty.objects.count(),
        "total_departments": Department.objects.count(),
        "faculty_data": FACULTY_DATA,
    }

    if request.method == "POST":

        confirmation = request.POST.get("confirmation", "").strip()

        if confirmation != "RESTORE ELAMIN ACADEMIC RECORDS":
            messages.error(
                request,
                "Confirmation phrase is incorrect. No records were changed."
            )
            return render(
                request,
                "academics/production_academic_restore.html",
                context
            )

        try:
            with transaction.atomic():

                faculties = list(
                    Faculty.objects.select_for_update().all()
                )

                departments = list(
                    Department.objects.select_for_update().all()
                )

                # Protect against unexpected production database changes.
                if len(faculties) != 1 or len(departments) != 1:
                    raise ValueError(
                        "The production database no longer has exactly "
                        "one faculty and one department. Restoration "
                        "was stopped without making changes."
                    )

                existing_faculty = faculties[0]
                existing_department = departments[0]

                if existing_faculty.name not in [
                    "Faculty of Computing",
                    "Faculty of Natural and Applied Sciences",
                ]:
                    raise ValueError(
                        "The existing faculty name is unexpected. "
                        "Restoration was stopped."
                    )

                if (
                    existing_department.name != "Cyber Security"
                    or existing_department.faculty_id != existing_faculty.id
                ):
                    raise ValueError(
                        "The existing department is not the expected "
                        "Cyber Security record. Restoration was stopped."
                    )

                # Check faculty-code conflicts before making changes.
                for item in FACULTY_DATA:
                    conflict = Faculty.objects.filter(
                        code=item["code"]
                    ).exclude(pk=existing_faculty.pk).exists()

                    if conflict:
                        raise ValueError(
                            f'Faculty code {item["code"]} is already '
                            "assigned to another faculty."
                        )

                # Check department-code conflicts before making changes.
                for item in FACULTY_DATA:
                    for department_name, department_code in item["departments"]:

                        conflict = Department.objects.filter(
                            code=department_code
                        ).exclude(pk=existing_department.pk).exists()

                        if conflict:
                            raise ValueError(
                                f"Department code {department_code} "
                                "is already assigned to another department."
                            )

                # Preserve the existing faculty database ID.
                existing_faculty.name = (
                    "Faculty of Natural and Applied Sciences"
                )
                existing_faculty.code = "NAS"
                existing_faculty.save()

                # Preserve the existing Cyber Security department ID.
                existing_department.name = "Cyber Security"
                existing_department.code = "CYB"
                existing_department.save()

                # Create the other faculties and missing departments.
                for item in FACULTY_DATA:

                    faculty, created = Faculty.objects.get_or_create(
                        name=item["name"],
                        defaults={"code": item["code"]},
                    )

                    if faculty.code != item["code"]:
                        faculty.code = item["code"]
                        faculty.save()

                    for department_name, department_code in item["departments"]:

                        department, created = Department.objects.get_or_create(
                            faculty=faculty,
                            name=department_name,
                            defaults={"code": department_code},
                        )

                        if department.code != department_code:
                            department.code = department_code
                            department.save()

                final_faculty_count = Faculty.objects.count()
                final_department_count = Department.objects.count()

                if (
                    final_faculty_count != 4
                    or final_department_count != 19
                ):
                    raise ValueError(
                        "The final record totals are unexpected. "
                        "All restoration changes have been rolled back."
                    )

            messages.success(
                request,
                "Academic records restored successfully. "
                "The production database now contains 4 faculties "
                "and 19 departments."
            )

            return redirect("production_academic_diagnostic")

        except (ValueError, IntegrityError) as error:

            messages.error(
                request,
                f"Restoration was not completed: {error}"
            )

            return render(
                request,
                "academics/production_academic_restore.html",
                context
            )

    return render(
        request,
        "academics/production_academic_restore.html",
        context
    )
