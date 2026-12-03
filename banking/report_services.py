from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

from .models import (
    Loan,
    LoanPayment,
    RepaymentSchedule,
    SavingsAccount,
    Transaction,
)

CENT = Decimal("0.01")


def money(value):
    return Decimal(str(value or "0.00")).quantize(CENT, rounding=ROUND_HALF_UP)


def build_financial_report_data():
    today = timezone.localdate()

    schedules = list(
        RepaymentSchedule.objects.select_related("loan__application__client").order_by(
            "loan_id", "installment_number"
        )
    )
    active_loans = list(
        Loan.objects.select_related("application__client")
        .filter(status=Loan.ACTIVE)
        .order_by("id")
    )
    payments = list(
        LoanPayment.objects.select_related("loan__application__client", "schedule").order_by(
            "-payment_date", "-id"
        )
    )
    delinquent_schedules = [
        item
        for item in schedules
        if item.due_date < today and item.status != RepaymentSchedule.PAID
    ]

    # Financial statement figures (Income, Expenses, Profit/Loss)
    interest_income = sum(
        (money(item.interest_due) for item in schedules),
        start=Decimal("0.00"),
    )
    repayment_total = sum(
        (money(payment.amount) for payment in payments),
        start=Decimal("0.00"),
    )
    total_income = money(interest_income + repayment_total)

    withdrawals_total = sum(
        (
            money(tx.amount)
            for tx in Transaction.objects.filter(transaction_type=Transaction.WITHDRAWAL)
        ),
        start=Decimal("0.00"),
    )
    total_expenses = money(withdrawals_total)
    net_profit_loss = money(total_income - total_expenses)

    total_savings_deposits = sum(
        (money(acc.balance) for acc in SavingsAccount.objects.all()),
        start=Decimal("0.00"),
    )
    total_active_loan_principal = sum(
        (money(loan.principal) for loan in active_loans),
        start=Decimal("0.00"),
    )
    total_active_outstanding = sum(
        (money(loan.outstanding_balance) for loan in active_loans),
        start=Decimal("0.00"),
    )

    return {
        "generated_on": str(today),
        "statement": {
            "total_income": total_income,
            "interest_income": interest_income,
            "repayment_total": repayment_total,
            "total_expenses": total_expenses,
            "net_profit_loss": net_profit_loss,
            "total_savings_deposits": total_savings_deposits,
            "total_active_loan_principal": total_active_loan_principal,
            "total_active_outstanding": total_active_outstanding,
        },
        "active_loans": active_loans,
        "delinquent_schedules": delinquent_schedules,
        "payments": payments,
    }