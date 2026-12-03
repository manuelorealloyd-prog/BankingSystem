from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError

from banking.models import SavingsAccount
from banking.savings_services import apply_daily_interest


class Command(BaseCommand):
    help = "Apply daily savings interest to all savings accounts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--annual-rate",
            type=str,
            required=True,
            help="Annual savings interest rate in percent.",
        )

    def handle(self, *args, **options):
        try:
            annual_rate = Decimal(options["annual_rate"])
        except (InvalidOperation, TypeError):
            raise CommandError("Enter a valid annual interest rate.")

        if (
            not annual_rate.is_finite()
            or annual_rate < 0
            or annual_rate > 100
        ):
            raise CommandError(
                "Annual interest rate must be between 0 and 100."
            )

        accounts = SavingsAccount.objects.order_by("pk")

        if not accounts.exists():
            self.stdout.write(
                self.style.WARNING("No savings accounts found.")
            )
            return

        processed = 0

        for account in accounts.iterator():
            try:
                posting = apply_daily_interest(
                    account_id=account.pk,
                    annual_rate=annual_rate,
                )

                self.stdout.write(
                    f"Account {account.account_number}: "
                    f"Interest ₱{posting.interest_amount}"
                )

                processed += 1

            except ValidationError as error:
                self.stdout.write(
                    self.style.ERROR(
                        f"Account {account.account_number}: "
                        f"{'; '.join(error.messages)}"
                    )
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Daily interest processing finished. "
                f"Accounts processed: {processed}"
            )
        )