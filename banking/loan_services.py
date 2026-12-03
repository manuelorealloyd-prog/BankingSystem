
import calendar
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .audit_services import record_audit
from .models import (
    Loan,
    LoanApplication,
    LoanPayment,
    RepaymentSchedule,
    SavingsAccount,
    Transaction,
)
from .notification_services import notify_loan_decision

CENT = Decimal("0.01")


def money(value):
    return Decimal(str(value)).quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )


def add_months(start_date, months):
    month_index = start_date.month - 1 + months
    year = start_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(
        start_date.day,
        calendar.monthrange(year, month)[1],
    )
    return date(year, month, day)


def evaluate_loan_eligibility(client, requested_amount):
    amount = money(requested_amount)

    savings_total = sum(
        (
            money(account.balance)
            for account in SavingsAccount.objects.filter(
                client=client
            )
        ),
        start=Decimal("0.00"),
    )

    monthly_income = money(
        getattr(client, "monthly_income", 0) or 0
    )
    credit_score = int(
        getattr(client, "credit_score", 0) or 0
    )

    reasons = []

    if amount <= Decimal("0.00"):
        reasons.append(
            "Requested loan amount must be greater than zero."
        )

    if credit_score < 600:
        reasons.append(
            f"Credit score ({credit_score}) is below "
            "the minimum required score of 600."
        )

    if monthly_income <= Decimal("0.00"):
        reasons.append(
            "A valid monthly income must be provided "
            "before applying for a loan."
        )
    elif amount > money(
        monthly_income * Decimal("6")
    ):
        reasons.append(
            "Requested loan amount exceeds 6 times "
            "your declared monthly income."
        )

    minimum_savings = money(
        amount * Decimal("0.20")
    )

    if savings_total < minimum_savings:
        reasons.append(
            f"Total savings balance ({savings_total}) "
            "is below 20% of the requested amount "
            f"(minimum required: {minimum_savings})."
        )

    return {
        "eligible": len(reasons) == 0,
        "reasons": reasons,
        "savings_total": savings_total,
        "monthly_income": monthly_income,
        "credit_score": credit_score,
        "minimum_savings_required": minimum_savings,
    }


@transaction.atomic
def review_loan(
    application_id,
    reviewer,
    decision,
    notes="",
):
    if decision not in (
        LoanApplication.APPROVED,
        LoanApplication.REJECTED,
    ):
        raise ValidationError("Invalid loan decision.")

    application = LoanApplication.objects.select_for_update().get(
        pk=application_id
    )

    if application.status != LoanApplication.PENDING:
        raise ValidationError(
            "This application has already been reviewed."
        )

    if decision == LoanApplication.APPROVED:
        eligibility = evaluate_loan_eligibility(
            application.client,
            application.requested_amount,
        )

        if not eligibility["eligible"]:
            raise ValidationError(
                "Cannot approve this application because "
                "eligibility requirements are not met: "
                + " ".join(eligibility["reasons"])
            )

    application.status = decision
    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.review_notes = notes

    application.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_notes",
        ]
    )

    record_audit(
        user=reviewer,
        action=f"LOAN_{decision}",
        details=(
            f"Application ID: {application.id}; "
            f"Requested amount: {application.requested_amount}; "
            f"Notes: {notes}"
        ),
    )

    notify_loan_decision(
        application,
        actor=reviewer,
    )

    if decision == LoanApplication.APPROVED:
        disburse_loan(
            application_id=application.pk,
            term_months=application.term_months,
            annual_interest_rate=Decimal("0.00"),
        )

    return application


@transaction.atomic
def disburse_loan(
    application_id,
    term_months,
    annual_interest_rate=Decimal("0.00"),
    first_due_date=None,
):
    application = LoanApplication.objects.select_for_update().get(
        pk=application_id
    )

    if application.status != LoanApplication.APPROVED:
        raise ValidationError(
            "Only approved applications can be disbursed."
        )

    if Loan.objects.filter(application=application).exists():
        raise ValidationError(
            "This application has already been disbursed."
        )

    if not 1 <= term_months <= 360:
        raise ValidationError(
            "Term must be between 1 and 360 months."
        )

    rate = Decimal(str(annual_interest_rate))

    if (
        not rate.is_finite()
        or not Decimal("0") <= rate <= Decimal("100")
    ):
        raise ValidationError(
            "Annual interest rate must be between 0 and 100."
        )

    principal = money(application.requested_amount)

    if principal <= 0:
        raise ValidationError(
            "Loan principal must be positive."
        )

    disbursed_on = timezone.localdate()

    if first_due_date is None:
        first_due_date = add_months(
            disbursed_on,
            1,
        )

    if first_due_date <= disbursed_on:
        raise ValidationError(
            "First due date must be in the future."
        )

    monthly_rate = rate / Decimal("1200")
    payment_count = Decimal(term_months)

    if monthly_rate == 0:
        regular_payment = money(
            principal / payment_count
        )
    else:
        factor = (
            Decimal("1") + monthly_rate
        ) ** term_months

        regular_payment = money(
            principal
            * monthly_rate
            * factor
            / (factor - 1)
        )

    loan = Loan.objects.create(
        application=application,
        principal=principal,
        annual_interest_rate=rate,
        term_months=term_months,
        outstanding_balance=principal,
    )

    account = (
        SavingsAccount.objects.select_for_update()
        .filter(client=application.client)
        .order_by("id")
        .first()
    )

    if account is None:
        import secrets

        account_number = (
            "1"
            + "".join(
                secrets.choice("0123456789")
                for _ in range(9)
            )
        )

        while SavingsAccount.objects.filter(
            account_number=account_number
        ).exists():
            account_number = (
                "1"
                + "".join(
                    secrets.choice("0123456789")
                    for _ in range(9)
                )
            )

        account = SavingsAccount.objects.create(
            client=application.client,
            account_number=account_number,
            balance=Decimal("0.00"),
        )

    SavingsAccount.objects.filter(
        pk=account.pk
    ).update(
        balance=F("balance") + principal
    )

    Transaction.objects.create(
        account=account,
        transaction_type=Transaction.DEPOSIT,
        amount=principal,
        reference_number=f"LOAN-{uuid.uuid4().hex}",
    )

    record_audit(
        user=None,
        action="LOAN_DISBURSED",
        details=(
            f"Loan #{loan.pk} disbursed to savings account "
            f"{account.account_number}; amount: {principal}"
        ),
    )

    balance = principal

    for installment_number in range(
        1,
        term_months + 1,
    ):
        interest_due = money(
            balance * monthly_rate
        )

        principal_due = money(
            regular_payment - interest_due
        )

        if (
            installment_number == term_months
            or principal_due > balance
        ):
            principal_due = balance

        amount_due = money(
            principal_due + interest_due
        )

        RepaymentSchedule.objects.create(
            loan=loan,
            installment_number=installment_number,
            due_date=add_months(
                first_due_date,
                installment_number - 1,
            ),
            principal_due=principal_due,
            interest_due=interest_due,
            amount_due=amount_due,
        )

        balance = money(
            balance - principal_due
        )

    return loan


@transaction.atomic
def make_loan_payment(
    schedule_id,
    amount,
    user=None,
):
    amount = money(amount)

    if amount <= 0:
        raise ValidationError(
            "Payment must be greater than zero."
        )

    schedule = (
        RepaymentSchedule.objects.select_for_update()
        .select_related("loan__application__client")
        .get(pk=schedule_id)
    )

    loan = Loan.objects.select_for_update().get(
        pk=schedule.loan_id
    )

    client = loan.application.client

    if loan.status != Loan.ACTIVE:
        raise ValidationError(
            "This loan is not active."
        )

    if schedule.status == RepaymentSchedule.PAID:
        raise ValidationError(
            "This installment has already been paid."
        )

    installment_remaining = money(
        schedule.amount_due - schedule.amount_paid
    )

    if amount != installment_remaining:
        raise ValidationError(
            "Pay the exact remaining installment amount: "
            f"{installment_remaining}"
        )

    account = (
        SavingsAccount.objects.select_for_update()
        .filter(
            client=client,
            balance__gte=amount,
        )
        .order_by("id")
        .first()
    )

    if account is None:
        raise ValidationError(
            "Insufficient savings balance to pay "
            "this loan installment."
        )

    SavingsAccount.objects.filter(
        pk=account.pk,
        balance__gte=amount,
    ).update(
        balance=F("balance") - amount
    )

    payment = LoanPayment.objects.create(
        loan=loan,
        schedule=schedule,
        amount=amount,
        reference_number=f"LPY-{uuid.uuid4().hex.upper()}",
    )

    Transaction.objects.create(
        account=account,
        transaction_type=Transaction.WITHDRAWAL,
        amount=amount,
        reference_number=f"LPM-{uuid.uuid4().hex.upper()}",
    )

    principal_paid = min(
        schedule.principal_due,
        loan.outstanding_balance,
    )

    schedule.amount_paid = money(
        schedule.amount_paid + amount
    )
    schedule.status = RepaymentSchedule.PAID

    schedule.save(
        update_fields=[
            "amount_paid",
            "status",
        ]
    )

    loan.outstanding_balance = max(
        Decimal("0.00"),
        money(
            loan.outstanding_balance - principal_paid
        ),
    )

    if loan.outstanding_balance == Decimal("0.00"):
        loan.status = Loan.PAID

    loan.save(
        update_fields=[
            "outstanding_balance",
            "status",
        ]
    )

    record_audit(
        user=user,
        action="LOAN_PAYMENT",
        details=(
            f"Loan ID: {loan.id}; "
            f"Payment reference: {payment.reference_number}; "
            f"Amount: {payment.amount}; "
            f"Deducted from savings account: "
            f"{account.account_number}; "
            f"Remaining principal: {loan.outstanding_balance}"
        ),
    )

    return loan


def generate_loan_agreement_pdf(loan):
    loan = (
        Loan.objects.select_related(
            "application__client__user"
        )
        .prefetch_related("repayment_schedule")
        .get(pk=loan.pk)
    )

    application = loan.application
    client = application.client

    schedules = list(
        loan.repayment_schedule.order_by(
            "installment_number"
        )
    )

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        title=f"Loan Agreement #{loan.pk}",
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph(
            "LOAN AGREEMENT",
            styles["Title"],
        )
    )

    elements.append(
        Paragraph(
            f"Loan ID: #{loan.pk} | "
            f"Application ID: #{application.pk} | "
            f"Application Status: {application.status}",
            styles["Normal"],
        )
    )

    elements.append(Spacer(1, 14))

    elements.append(
        Paragraph(
            "1. Borrower & Loan Summary",
            styles["Heading2"],
        )
    )

    summary_data = [
        [
            "Borrower Name",
            client.full_name,
            "Loan Status",
            loan.status,
        ],
        [
            "Phone Number",
            client.phone_number,
            "Disbursed Date",
            str(
                timezone.localtime(
                    loan.disbursed_at
                ).date()
            ),
        ],
        [
            "Address",
            client.address or "N/A",
            "Principal Amount",
            f"{money(loan.principal)}",
        ],
        [
            "Username",
            client.user.get_username(),
            "Annual Interest Rate",
            f"{money(loan.annual_interest_rate)}%",
        ],
        [
            "Loan Purpose",
            application.purpose or "N/A",
            "Term / Outstanding",
            (
                f"{loan.term_months} mos / "
                f"{money(loan.outstanding_balance)}"
            ),
        ],
    ]

    summary_table = Table(
        summary_data,
        colWidths=[
            110,
            175,
            115,
            140,
        ],
    )

    summary_table.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (0, -1),
                    colors.HexColor("#eef4fb"),
                ),
                (
                    "BACKGROUND",
                    (2, 0),
                    (2, -1),
                    colors.HexColor("#eef4fb"),
                ),
                (
                    "FONTNAME",
                    (0, 0),
                    (0, -1),
                    "Helvetica-Bold",
                ),
                (
                    "FONTNAME",
                    (2, 0),
                    (2, -1),
                    "Helvetica-Bold",
                ),
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.5,
                    colors.HexColor("#cbd5e1"),
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP",
                ),
                (
                    "PADDING",
                    (0, 0),
                    (-1, -1),
                    6,
                ),
            ]
        )
    )

    elements.append(summary_table)
    elements.append(Spacer(1, 16))

    elements.append(
        Paragraph(
            "2. Repayment Schedule",
            styles["Heading2"],
        )
    )

    schedule_rows = [
        [
            "#",
            "Due Date",
            "Principal",
            "Interest",
            "Total Due",
            "Status",
        ]
    ]

    for item in schedules:
        schedule_rows.append(
            [
                str(item.installment_number),
                str(item.due_date),
                f"{money(item.principal_due)}",
                f"{money(item.interest_due)}",
                f"{money(item.amount_due)}",
                item.status,
            ]
        )

    schedule_table = Table(
        schedule_rows,
        colWidths=[
            40,
            100,
            100,
            100,
            110,
            90,
        ],
        repeatRows=1,
    )

    schedule_table.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    colors.HexColor("#0b2545"),
                ),
                (
                    "TEXTCOLOR",
                    (0, 0),
                    (-1, 0),
                    colors.white,
                ),
                (
                    "FONTNAME",
                    (0, 0),
                    (-1, 0),
                    "Helvetica-Bold",
                ),
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.5,
                    colors.HexColor("#cbd5e1"),
                ),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [
                        colors.white,
                        colors.HexColor("#f8fafc"),
                    ],
                ),
                (
                    "ALIGN",
                    (2, 1),
                    (4, -1),
                    "RIGHT",
                ),
                (
                    "PADDING",
                    (0, 0),
                    (-1, -1),
                    5,
                ),
            ]
        )
    )

    elements.append(schedule_table)
    elements.append(Spacer(1, 24))

    elements.append(
        Paragraph(
            "3. Acknowledgments & Signatures",
            styles["Heading2"],
        )
    )

    sig_data = [
        [
            "______________________________",
            "______________________________",
        ],
        [
            f"Borrower: {client.full_name}",
            "Authorized Bank Officer",
        ],
    ]

    sig_table = Table(
        sig_data,
        colWidths=[
            270,
            270,
        ],
    )

    sig_table.setStyle(
        TableStyle(
            [
                (
                    "ALIGN",
                    (0, 0),
                    (-1, -1),
                    "CENTER",
                ),
                (
                    "PADDING",
                    (0, 0),
                    (-1, -1),
                    4,
                ),
            ]
        )
    )

    elements.append(sig_table)

    doc.build(elements)

    pdf_bytes = buffer.getvalue()
    buffer.close()

    return pdf_bytes
