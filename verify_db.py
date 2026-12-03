import os
import sys
import django


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()

    from django.db import connection
    from banking.models import (
        AuditLog,
        Client,
        Loan,
        LoanApplication,
        LoanPayment,
        Notification,
        RepaymentSchedule,
        SavingsAccount,
        Transaction,
    )

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        row = cursor.fetchone()

    print(f"Database vendor: {connection.vendor}")
    print(f"Connection check result: {row}")
    print(f"Clients: {Client.objects.count()}")
    print(f"SavingsAccounts: {SavingsAccount.objects.count()}")
    print(f"Transactions: {Transaction.objects.count()}")
    print(f"LoanApplications: {LoanApplication.objects.count()}")
    print(f"Loans: {Loan.objects.count()}")
    print(f"RepaymentSchedules: {RepaymentSchedule.objects.count()}")
    print(f"LoanPayments: {LoanPayment.objects.count()}")
    print(f"Notifications: {Notification.objects.count()}")
    print(f"AuditLogs: {AuditLog.objects.count()}")


if __name__ == "__main__":
    main()
    sys.exit(0)
