
import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import (
    SavingsAccount,
    Transaction,
    MoneyTransfer,
    DailyInterestPosting,
    AuditLog,
    DepositRequest,
)


CENT = Decimal("0.01")


def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def validate_amount(amount):
    amount = money(amount)

    if amount <= 0:
        raise ValidationError("Amount must be greater than zero.")

    return amount


@transaction.atomic
def request_cash_deposit(account_id, amount, user, ip_address=None):
    amount = validate_amount(amount)

    account = SavingsAccount.objects.select_for_update().get(
        pk=account_id
    )

    if not user or not user.is_authenticated:
        raise ValidationError("You must be logged in to request a deposit.")

    if account.client.user_id != user.pk:
        raise ValidationError(
            "You cannot deposit into another person's account."
        )

    deposit_request = DepositRequest.objects.create(
        account=account,
        requested_by=user,
        amount=amount,
        reference_number=f"DREQ-{uuid.uuid4().hex[:20].upper()}",
    )

    AuditLog.objects.create(
        user=user,
        action="CASH_DEPOSIT_REQUESTED",
        details=(
            f"Cash deposit request {deposit_request.reference_number} "
            f"for ₱{amount} to account {account.account_number}. "
            "Awaiting staff verification."
        ),
        ip_address=ip_address,
    )

    return deposit_request


@transaction.atomic
def review_cash_deposit(
    request_id,
    reviewer,
    decision,
    notes="",
    ip_address=None,
):
    deposit_request = (
        DepositRequest.objects.select_for_update()
        .select_related("account", "account__client")
        .get(pk=request_id)
    )

    decision = decision.upper().strip()

    if deposit_request.status != DepositRequest.PENDING:
        raise ValidationError(
            "This deposit request has already been reviewed."
        )

    if decision not in (
        DepositRequest.APPROVED,
        DepositRequest.REJECTED,
    ):
        raise ValidationError("Invalid deposit decision.")

    if (
        not reviewer
        or not reviewer.is_authenticated
        or not reviewer.is_staff
    ):
        raise ValidationError(
            "Only authorized staff can review deposits."
        )

    if decision == DepositRequest.APPROVED:
        account = SavingsAccount.objects.select_for_update().get(
            pk=deposit_request.account_id
        )

        SavingsAccount.objects.filter(pk=account.pk).update(
            balance=F("balance") + deposit_request.amount
        )

        Transaction.objects.create(
            account=account,
            transaction_type=Transaction.DEPOSIT,
            amount=deposit_request.amount,
            reference_number=f"DEP-{uuid.uuid4().hex[:20].upper()}",
        )

        deposit_request.status = DepositRequest.APPROVED
        action = "CASH_DEPOSIT_APPROVED"
        result_message = (
            "Deposit approved and savings balance credited."
        )

    else:
        deposit_request.status = DepositRequest.REJECTED
        action = "CASH_DEPOSIT_REJECTED"
        result_message = (
            "Deposit request rejected. No money was credited."
        )

    deposit_request.reviewed_by = reviewer
    deposit_request.reviewed_at = timezone.now()
    deposit_request.review_notes = notes.strip()

    deposit_request.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_notes",
        ]
    )

    AuditLog.objects.create(
        user=reviewer,
        action=action,
        details=(
            f"{deposit_request.reference_number} "
            f"for account {deposit_request.account.account_number}. "
            f"Amount: ₱{deposit_request.amount}. "
            f"Notes: {notes.strip() or 'None'}"
        ),
        ip_address=ip_address,
    )

    return deposit_request, result_message


@transaction.atomic
def deposit_savings(account_id, amount, user=None, ip_address=None):
    amount = validate_amount(amount)

    account = SavingsAccount.objects.select_for_update().get(pk=account_id)

    SavingsAccount.objects.filter(pk=account.pk).update(
        balance=F("balance") + amount
    )

    Transaction.objects.create(
        account=account,
        transaction_type=Transaction.DEPOSIT,
        amount=amount,
        reference_number=f"DEP-{uuid.uuid4().hex[:20].upper()}",
    )

    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action="SAVINGS_DEPOSIT",
        details=f"Deposited {amount} to account {account.account_number}",
        ip_address=ip_address,
    )

    account.refresh_from_db()
    return account


@transaction.atomic
def withdraw_savings(account_id, amount, user=None, ip_address=None):
    amount = validate_amount(amount)

    account = SavingsAccount.objects.select_for_update().get(pk=account_id)

    if account.balance < amount:
        raise ValidationError("Insufficient savings balance.")

    SavingsAccount.objects.filter(
        pk=account.pk,
        balance__gte=amount,
    ).update(balance=F("balance") - amount)

    Transaction.objects.create(
        account=account,
        transaction_type=Transaction.WITHDRAWAL,
        amount=amount,
        reference_number=f"WDR-{uuid.uuid4().hex[:20].upper()}",
    )

    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action="SAVINGS_WITHDRAWAL",
        details=f"Withdrew {amount} from account {account.account_number}",
        ip_address=ip_address,
    )

    account.refresh_from_db()
    return account


@transaction.atomic
def make_money_transfer(
    sender_account_id,
    amount,
    transfer_type,
    recipient_name,
    recipient_account_number,
    user=None,
    ip_address=None,
):
    amount = validate_amount(amount)

    if transfer_type not in dict(MoneyTransfer.TRANSFER_TYPES):
        raise ValidationError("Invalid transfer type.")

    recipient_name = (recipient_name or "").strip()
    recipient_account_number = (
        recipient_account_number or ""
    ).strip()

    if not recipient_name or not recipient_account_number:
        raise ValidationError("Recipient information is required.")

    sender = SavingsAccount.objects.select_for_update().get(
        pk=sender_account_id
    )

    if (
        user
        and user.is_authenticated
        and sender.client.user_id != user.pk
        and not user.is_staff
    ):
        raise ValidationError(
            "You cannot transfer money from another person's account."
        )

    recipient = None

    # BANK transfers can credit another BankingSystem savings account
    # when the entered account number belongs to an existing account.
    if transfer_type in (
        MoneyTransfer.BANK,
        MoneyTransfer.SAVINGS,
    ):
        recipient_id = (
            SavingsAccount.objects.filter(
                account_number=recipient_account_number
            )
            .values_list("pk", flat=True)
            .first()
        )

        if recipient_id is not None:
            if recipient_id == sender.pk:
                raise ValidationError(
                    "You cannot transfer money to your own account."
                )

            # Lock both accounts in primary-key order.
            account_ids = sorted([sender.pk, recipient_id])

            locked_accounts = {
                account.pk: account
                for account in SavingsAccount.objects.select_for_update()
                .filter(pk__in=account_ids)
                .order_by("pk")
            }

            sender = locked_accounts[sender.pk]
            recipient = locked_accounts[recipient_id]

            if (
                transfer_type == MoneyTransfer.SAVINGS
                and sender.client_id != recipient.client_id
            ):
                raise ValidationError(
                    "Savings transfers are only allowed between "
                    "your own savings accounts."
                )

        elif transfer_type == MoneyTransfer.SAVINGS:
            raise ValidationError(
                "Recipient savings account was not found."
            )

    if sender.balance < amount:
        raise ValidationError("Insufficient savings balance.")

    # Deduct from the sender.
    updated = SavingsAccount.objects.filter(
        pk=sender.pk,
        balance__gte=amount,
    ).update(
        balance=F("balance") - amount
    )

    if updated != 1:
        raise ValidationError("Insufficient savings balance.")

    # Credit the recipient if this is an internal account transfer.
    if recipient is not None:
        SavingsAccount.objects.filter(
            pk=recipient.pk
        ).update(
            balance=F("balance") + amount
        )

        Transaction.objects.create(
            account=recipient,
            transaction_type=Transaction.DEPOSIT,
            amount=amount,
            reference_number=f"TRIN-{uuid.uuid4().hex[:20].upper()}",
        )

    # Record the sender's withdrawal.
    Transaction.objects.create(
        account=sender,
        transaction_type=Transaction.WITHDRAWAL,
        amount=amount,
        reference_number=f"TROUT-{uuid.uuid4().hex[:20].upper()}",
    )

    transfer = MoneyTransfer.objects.create(
        sender_account=sender,
        recipient_account=recipient,
        transfer_type=transfer_type,
        recipient_name=recipient_name,
        recipient_account_number=recipient_account_number,
        amount=amount,
        reference_number=f"TRF-{uuid.uuid4().hex[:20].upper()}",
    )

    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action="MONEY_TRANSFER",
        details=(
            f"Transferred ₱{amount} from "
            f"{sender.account_number} to {recipient_account_number} "
            f"using {transfer_type}. "
            f"Internal recipient: "
            f"{recipient.account_number if recipient else 'External'}."
        ),
        ip_address=ip_address,
    )

    return transfer


@transaction.atomic
def apply_daily_interest(account_id, annual_rate, posting_date=None, user=None):
    annual_rate = Decimal(str(annual_rate))

    if annual_rate < 0 or annual_rate > 100:
        raise ValidationError(
            "Interest rate must be between 0 and 100."
        )

    posting_date = posting_date or timezone.localdate()

    account = SavingsAccount.objects.select_for_update().get(pk=account_id)

    existing = DailyInterestPosting.objects.filter(
        account=account,
        posting_date=posting_date,
    ).first()

    if existing:
        return existing

    opening_balance = money(account.balance)

    daily_rate = annual_rate / Decimal("100") / Decimal("365")
    interest_amount = money(opening_balance * daily_rate)
    closing_balance = money(opening_balance + interest_amount)

    SavingsAccount.objects.filter(pk=account.pk).update(
        balance=F("balance") + interest_amount
    )

    posting = DailyInterestPosting.objects.create(
        account=account,
        posting_date=posting_date,
        opening_balance=opening_balance,
        annual_interest_rate=annual_rate,
        interest_amount=interest_amount,
        closing_balance=closing_balance,
    )

    if interest_amount > 0:
        Transaction.objects.create(
            account=account,
            transaction_type=Transaction.DEPOSIT,
            amount=interest_amount,
            reference_number=f"INT-{uuid.uuid4().hex[:20].upper()}",
        )

    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action="DAILY_SAVINGS_INTEREST",
        details=(
            f"Daily interest credited to {account.account_number}. "
            f"Rate: {annual_rate}%, Interest: {interest_amount}"
        ),
    )

    return posting


def credit_savings_interest(account_id, annual_rate, days=1, user=None):
    account = SavingsAccount.objects.get(pk=account_id)

    annual_rate = Decimal(str(annual_rate))
    daily_rate = annual_rate / Decimal("100") / Decimal("365")

    interest = money(
        account.balance * daily_rate * Decimal(str(days))
    )

    if interest <= 0:
        return account

    return deposit_savings(
        account_id,
        interest,
        user=user,
    )
