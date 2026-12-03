from decimal import Decimal
from io import BytesIO

from django.contrib.auth.decorators import user_passes_test
from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import (
    AuditLog,
    Loan,
    LoanPayment,
    RepaymentSchedule,
    SavingsAccount,
    Transaction,
)


def staff_required(user):
    return user.is_authenticated and user.is_staff


def get_report_data():
    today = timezone.localdate()

    savings = SavingsAccount.objects.select_related("client").order_by("account_number")
    transactions = Transaction.objects.select_related(
        "account", "account__client"
    ).order_by("-transaction_date")
    loans = Loan.objects.select_related(
        "application", "application__client"
    ).order_by("-disbursed_at")
    payments = LoanPayment.objects.select_related(
        "loan", "loan__application", "loan__application__client", "schedule"
    ).order_by("-payment_date")
    delinquent_schedules = (
        RepaymentSchedule.objects.select_related(
            "loan", "loan__application", "loan__application__client"
        )
        .filter(status=RepaymentSchedule.PENDING, due_date__lt=today)
        .order_by("due_date", "loan_id", "installment_number")
    )

    total_savings_balance = savings.aggregate(total=Sum("balance"))["total"] or Decimal("0.00")
    total_loan_principal = loans.aggregate(total=Sum("principal"))["total"] or Decimal("0.00")
    total_outstanding_loans = (
        loans.aggregate(total=Sum("outstanding_balance"))["total"] or Decimal("0.00")
    )
    total_repayments = payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_interest_income = (
        RepaymentSchedule.objects.filter(status=RepaymentSchedule.PAID).aggregate(
            total=Sum("interest_due")
        )["total"]
        or Decimal("0.00")
    )
    total_savings_interest_expense = (
        Transaction.objects.filter(
            transaction_type=Transaction.DEPOSIT,
            reference_number__startswith="INT-",
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )
    net_operating_income = total_interest_income - total_savings_interest_expense

    summary = {
        "total_savings_balance": total_savings_balance,
        "total_loan_principal": total_loan_principal,
        "total_outstanding_loans": total_outstanding_loans,
        "total_repayments": total_repayments,
        "total_interest_income": total_interest_income,
        "total_savings_interest_expense": total_savings_interest_expense,
        "net_operating_income": net_operating_income,
    }

    return savings, transactions, loans, payments, delinquent_schedules, summary


def _auto_fit_sheets(workbook):
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        if sheet.max_row > 1 and sheet.max_column > 0:
            sheet.auto_filter.ref = sheet.dimensions
        for column in sheet.columns:
            col_letter = column[0].column_letter
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[col_letter].width = min(width + 3, 40)


@user_passes_test(staff_required)
def export_excel(request):
    savings, transactions, loans, payments, delinquent_schedules, summary = get_report_data()

    workbook = Workbook()

    summary_sheet = workbook.active
    summary_sheet.title = "Financial Summary"
    summary_sheet.append(["Metric", "Amount"])
    summary_sheet.append(["Total Savings Balance", float(summary["total_savings_balance"])])
    summary_sheet.append(["Total Loan Principal Disbursed", float(summary["total_loan_principal"])])
    summary_sheet.append(["Total Outstanding Loan Balance", float(summary["total_outstanding_loans"])])
    summary_sheet.append(["Total Repayments Received", float(summary["total_repayments"])])
    summary_sheet.append(["Interest Income (Paid Installments)", float(summary["total_interest_income"])])
    summary_sheet.append(["Savings Interest Expense", float(summary["total_savings_interest_expense"])])
    summary_sheet.append(["Net Operating Income", float(summary["net_operating_income"])])

    savings_sheet = workbook.create_sheet("Savings")
    savings_sheet.append(["Account Number", "Client", "Balance", "Created At"])
    for account in savings:
        savings_sheet.append([
            account.account_number,
            account.client.full_name,
            float(account.balance),
            account.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    transaction_sheet = workbook.create_sheet("Transactions")
    transaction_sheet.append([
        "Reference Number",
        "Account Number",
        "Client",
        "Type",
        "Amount",
        "Date",
    ])
    for item in transactions:
        transaction_sheet.append([
            item.reference_number,
            item.account.account_number,
            item.account.client.full_name,
            item.transaction_type,
            float(item.amount),
            item.transaction_date.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    loan_sheet = workbook.create_sheet("Loans")
    loan_sheet.append([
        "Loan ID",
        "Client",
        "Principal",
        "Outstanding Balance",
        "Interest Rate (%)",
        "Term (Months)",
        "Status",
        "Disbursed At",
    ])
    for loan in loans:
        loan_sheet.append([
            loan.pk,
            loan.application.client.full_name,
            float(loan.principal),
            float(loan.outstanding_balance),
            float(loan.annual_interest_rate),
            loan.term_months,
            loan.status,
            loan.disbursed_at.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    repayment_sheet = workbook.create_sheet("Repayments")
    repayment_sheet.append([
        "Reference Number",
        "Loan ID",
        "Client",
        "Installment #",
        "Amount",
        "Payment Date",
    ])
    for payment in payments:
        repayment_sheet.append([
            payment.reference_number,
            payment.loan_id,
            payment.loan.application.client.full_name,
            payment.schedule.installment_number,
            float(payment.amount),
            timezone.localtime(payment.payment_date).strftime("%Y-%m-%d %H:%M:%S"),
        ])

    delinquent_sheet = workbook.create_sheet("Delinquent")
    delinquent_sheet.append([
        "Loan ID",
        "Client",
        "Installment #",
        "Due Date",
        "Amount Due",
        "Amount Paid",
        "Status",
    ])
    for item in delinquent_schedules:
        delinquent_sheet.append([
            item.loan_id,
            item.loan.application.client.full_name,
            item.installment_number,
            item.due_date.strftime("%Y-%m-%d"),
            float(item.amount_due),
            float(item.amount_paid),
            item.status,
        ])

    _auto_fit_sheets(workbook)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = (
        'attachment; filename="banking_financial_report.xlsx"'
    )
    return response


@user_passes_test(staff_required)
def export_pdf(request):
    savings, transactions, loans, payments, delinquent_schedules, summary = get_report_data()

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(letter),
        rightMargin=25,
        leftMargin=25,
        topMargin=30,
        bottomMargin=30,
    )

    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Banking System Financial Report", styles["Title"]),
        Paragraph(
            f"Generated: {timezone.localtime().strftime('%Y-%m-%d %H:%M:%S')}",
            styles["Normal"],
        ),
        Spacer(1, 18),
    ]

    def add_table(title, headers, rows):
        elements.append(Paragraph(title, styles["Heading2"]))
        data = [headers] + (rows if rows else [["No records found"] + [""] * (len(headers) - 1)])

        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                colors.white,
                colors.HexColor("#F0F4F8"),
            ]),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 18))

    add_table(
        "Financial Summary",
        ["Metric", "Amount"],
        [
            ["Total Savings Balance", str(summary["total_savings_balance"])],
            ["Total Loan Principal Disbursed", str(summary["total_loan_principal"])],
            ["Total Outstanding Loan Balance", str(summary["total_outstanding_loans"])],
            ["Total Repayments Received", str(summary["total_repayments"])],
            ["Interest Income (Paid Installments)", str(summary["total_interest_income"])],
            ["Savings Interest Expense", str(summary["total_savings_interest_expense"])],
            ["Net Operating Income", str(summary["net_operating_income"])],
        ],
    )

    add_table(
        "Savings Accounts",
        ["Account Number", "Client", "Balance", "Created At"],
        [
            [
                a.account_number,
                a.client.full_name,
                str(a.balance),
                a.created_at.strftime("%Y-%m-%d"),
            ]
            for a in savings
        ],
    )

    add_table(
        "Transactions",
        ["Reference", "Account", "Client", "Type", "Amount", "Date"],
        [
            [
                t.reference_number,
                t.account.account_number,
                t.account.client.full_name,
                t.transaction_type,
                str(t.amount),
                t.transaction_date.strftime("%Y-%m-%d"),
            ]
            for t in transactions
        ],
    )

    add_table(
        "Loans",
        ["Loan ID", "Client", "Principal", "Outstanding", "Rate (%)", "Term", "Status"],
        [
            [
                loan.pk,
                loan.application.client.full_name,
                str(loan.principal),
                str(loan.outstanding_balance),
                str(loan.annual_interest_rate),
                loan.term_months,
                loan.status,
            ]
            for loan in loans
        ],
    )

    add_table(
        "Repayments",
        ["Reference", "Loan ID", "Client", "Installment #", "Amount", "Date"],
        [
            [
                p.reference_number,
                p.loan_id,
                p.loan.application.client.full_name,
                p.schedule.installment_number,
                str(p.amount),
                timezone.localtime(p.payment_date).strftime("%Y-%m-%d"),
            ]
            for p in payments
        ],
    )

    add_table(
        "Delinquent Installments",
        ["Loan ID", "Client", "Installment #", "Due Date", "Amount Due", "Paid", "Status"],
        [
            [
                item.loan_id,
                item.loan.application.client.full_name,
                item.installment_number,
                item.due_date.strftime("%Y-%m-%d"),
                str(item.amount_due),
                str(item.amount_paid),
                item.status,
            ]
            for item in delinquent_schedules
        ],
    )

    document.build(elements)
    output.seek(0)

    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = (
        'attachment; filename="banking_financial_report.pdf"'
    )
    return response


@user_passes_test(staff_required)
def export_audit_excel(request):
    logs = AuditLog.objects.select_related("user").order_by("-timestamp")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Audit Logs"
    sheet.append(["Timestamp", "User", "Action", "Details", "IP Address"])

    for log in logs:
        sheet.append([
            timezone.localtime(log.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
            log.user.get_username() if log.user else "SYSTEM",
            log.action,
            log.details,
            log.ip_address or "",
        ])

    _auto_fit_sheets(workbook)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = 'attachment; filename="banking_audit_logs.xlsx"'
    return response