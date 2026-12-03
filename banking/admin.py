from io import BytesIO

from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook

from .models import (
    AuditLog,
    Client,
    Loan,
    LoanApplication,
    LoanPayment,
    RepaymentSchedule,
    SavingsAccount,
    Transaction,
)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "full_name",
        "phone_number",
        "monthly_income",
        "credit_score",
        "has_id_document",
        "created_at",
    )
    search_fields = ("full_name", "phone_number", "user__username")
    readonly_fields = ("created_at",)

    @admin.display(boolean=True, description="ID Uploaded")
    def has_id_document(self, obj):
        return bool(obj.id_document)


@admin.register(SavingsAccount)
class SavingsAccountAdmin(admin.ModelAdmin):
    list_display = ("id", "account_number", "client", "balance", "created_at")
    search_fields = ("account_number", "client__full_name")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "reference_number",
        "account",
        "transaction_type",
        "amount",
        "transaction_date",
    )
    search_fields = ("reference_number", "account__account_number")
    list_filter = ("transaction_type", "transaction_date")


@admin.register(LoanApplication)
class LoanApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "client",
        "requested_amount",
        "status",
        "application_date",
        "reviewed_by",
    )
    search_fields = ("client__full_name",)
    list_filter = ("status", "application_date")
    readonly_fields = ("application_date", "reviewed_at")


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "application",
        "principal",
        "outstanding_balance",
        "status",
        "disbursed_at",
    )
    list_filter = ("status",)


@admin.register(RepaymentSchedule)
class RepaymentScheduleAdmin(admin.ModelAdmin):
    list_display = (
        "loan",
        "installment_number",
        "due_date",
        "amount_due",
        "amount_paid",
        "status",
    )
    list_filter = ("status",)


@admin.register(LoanPayment)
class LoanPaymentAdmin(admin.ModelAdmin):
    list_display = (
        "reference_number",
        "loan",
        "schedule",
        "amount",
        "payment_date",
    )
    readonly_fields = (
        "loan",
        "schedule",
        "amount",
        "reference_number",
        "payment_date",
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "user", "action", "ip_address")
    list_filter = ("action", "timestamp")
    search_fields = ("action", "details", "user__username")
    readonly_fields = (
        "user",
        "action",
        "details",
        "timestamp",
        "ip_address",
    )
    actions = ["export_selected_to_excel"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Export selected audit logs to Excel")
    def export_selected_to_excel(self, request, queryset):
        logs = queryset.select_related("user").order_by("-timestamp")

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

        for column in sheet.columns:
            col_letter = column[0].column_letter
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[col_letter].width = min(width + 3, 40)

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