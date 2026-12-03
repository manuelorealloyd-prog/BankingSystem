
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from banking.models import SavingsAccount
from banking.savings_services import apply_daily_interest
from banking.notification_services import (
    send_due_date_reminders,
    notify_admins_overdue_loans,
)


class Command(BaseCommand):
    help = (
        "Post daily savings interest and send "
        "loan reminders and overdue alerts."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--annual-rate",
            required=True,
            help="Annual savings interest rate in percent, e.g. 5.00.",
        )
        parser.add_argument(
            "--reminder-days",
            type=int,
            default=3,
            help="Send reminders for installments due within this many days.",
        )

    def handle(self, *args, **options):
        try:
            annual_rate = Decimal(options["annual_rate"])
        except (InvalidOperation, TypeError):
            raise CommandError(
                "Enter a valid annual interest rate."
            )

        if (
            not annual_rate.is_finite()
            or annual_rate < 0
            or annual_rate > 100
        ):
            raise CommandError(
                "Annual interest rate must be between 0 and 100."
            )

        reminder_days = options["reminder_days"]

        if reminder_days < 0:
            raise CommandError(
                "Reminder days cannot be negative."
            )

        processed = 0

        accounts = SavingsAccount.objects.order_by("pk")

        for account in accounts.iterator():
            try:
                posting = apply_daily_interest(
                    account_id=account.pk,
                    annual_rate=annual_rate,
                    posting_date=timezone.localdate(),
                )

                self.stdout.write(
                    f"{account.account_number}: "
                    f"interest ₱{posting.interest_amount}"
                )

                processed += 1

            except ValidationError as error:
                self.stderr.write(
                    f"{account.account_number}: "
                    f"{'; '.join(error.messages)}"
                )

        reminders = send_due_date_reminders(
            days_ahead=reminder_days
        )

        overdue = notify_admins_overdue_loans()

        self.stdout.write(
            self.style.SUCCESS(
                "Daily banking tasks finished. "
                f"Accounts processed: {processed}; "
                f"reminder notifications: {len(reminders)}; "
                f"overdue alerts: {len(overdue)}."
            )
        )
