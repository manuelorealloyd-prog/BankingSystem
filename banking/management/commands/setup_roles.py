
from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

from banking.models import (
    Client,
    SavingsAccount,
    Transaction,
    LoanApplication,
    Loan,
    RepaymentSchedule,
    LoanPayment,
)


class Command(BaseCommand):
    help = "Create the default Banking System user roles"

    def handle(self, *args, **options):
        role_names = [
            "Administrators",
            "Loan Officers",
            "Borrowers",
        ]

        for role_name in role_names:
            Group.objects.get_or_create(name=role_name)

        staff_models = [
            Client,
            SavingsAccount,
            Transaction,
            LoanApplication,
            Loan,
            RepaymentSchedule,
            LoanPayment,
        ]

        staff_permissions = Permission.objects.none()

        for model in staff_models:
            content_type = ContentType.objects.get_for_model(model)
            permissions = Permission.objects.filter(
                content_type=content_type
            )
            staff_permissions = staff_permissions | permissions

        Group.objects.get(name="Administrators").permissions.set(
            staff_permissions
        )

        Group.objects.get(name="Loan Officers").permissions.set(
            staff_permissions.filter(
                codename__in=[
                    "view_client",
                    "view_savingsaccount",
                    "view_transaction",
                    "view_loanapplication",
                    "add_loanapplication",
                    "change_loanapplication",
                    "view_loan",
                    "view_repaymentschedule",
                    "view_loanpayment",
                ]
            )
        )

        Group.objects.get(name="Borrowers").permissions.set(
            Permission.objects.filter(
                content_type__model__in=["client", "savingsaccount", "loanapplication"],
                codename__startswith="view_",
            )
        )

        self.stdout.write(
            self.style.SUCCESS("Banking System roles created successfully.")
        )
