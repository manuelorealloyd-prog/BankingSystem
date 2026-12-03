
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from .models import SavingsAccount, Transaction


@transaction.atomic
def deposit(account_id, amount):
    amount = Decimal(str(amount))

    if not amount.is_finite() or amount <= 0:
        raise ValidationError("Deposit amount must be greater than zero.")

    account = SavingsAccount.objects.select_for_update().get(pk=account_id)

    SavingsAccount.objects.filter(pk=account.pk).update(
        balance=F("balance") + amount
    )

    return Transaction.objects.create(
        account=account,
        transaction_type=Transaction.DEPOSIT,
        amount=amount,
        reference_number=uuid.uuid4().hex,
    )


@transaction.atomic
def withdraw(account_id, amount):
    amount = Decimal(str(amount))

    if not amount.is_finite() or amount <= 0:
        raise ValidationError("Withdrawal amount must be greater than zero.")

    account = SavingsAccount.objects.select_for_update().get(pk=account_id)

    updated = SavingsAccount.objects.filter(
        pk=account.pk,
        balance__gte=amount,
    ).update(balance=F("balance") - amount)

    if updated == 0:
        raise ValidationError("Insufficient funds.")

    return Transaction.objects.create(
        account=account,
        transaction_type=Transaction.WITHDRAWAL,
        amount=amount,
        reference_number=uuid.uuid4().hex,
    )
