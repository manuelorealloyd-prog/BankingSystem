from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from banking import report_views, views, transfer_views


urlpatterns = [
    path("", views.landing_redirect, name="home"),

    path("admin/", admin.site.urls),

    path(
        "accounts/",
        include("django.contrib.auth.urls"),
    ),

    path(
        "staff/console/",
        views.staff_console_view,
        name="staff_console",
    ),

    path(
        "dashboard/",
        views.staff_console_view,
    ),

    path(
        "reports/excel/",
        report_views.export_excel,
        name="export_excel",
    ),

    path(
        "reports/pdf/",
        report_views.export_pdf,
        name="export_pdf",
    ),

    path(
        "reports/audit/excel/",
        report_views.export_audit_excel,
        name="export_audit_excel",
    ),

    path(
        "customer/dashboard/",
        views.customer_dashboard,
        name="customer_dashboard",
    ),

    path(
        "profile/",
        views.client_profile_view,
        name="client_profile",
    ),

    path(
        "loans/apply/",
        views.loan_apply_view,
        name="apply_loan",
    ),

    path(
        "loans/schedules/<int:schedule_id>/pay/",
        views.pay_loan_installment,
        name="pay_loan_installment",
    ),

    path(
        "loans/<int:loan_id>/agreement/",
        views.loan_agreement_pdf_view,
        name="loan_agreement_pdf",
    ),

    path(
        "transactions/deposit/",
        views.savings_transaction_view,
        {"transaction_type": "deposit"},
        name="deposit_savings",
    ),

    path(
        "transactions/withdraw/",
        views.savings_transaction_view,
        {"transaction_type": "withdraw"},
        name="withdraw_savings",
    ),

    path(
        "transactions/transfer/",
        transfer_views.transfer_money_view,
        name="transfer_money",
    ),
]


if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )