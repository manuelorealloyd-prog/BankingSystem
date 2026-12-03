from django.db import migrations, models


def create_existing_repayment_transactions(apps, schema_editor):
    LoanPayment = apps.get_model("banking", "LoanPayment")
    Transaction = apps.get_model("banking", "Transaction")
    SavingsAccount = apps.get_model("banking", "SavingsAccount")

    for payment in LoanPayment.objects.select_related(
        "loan__application__client"
    ).iterator():
        reference = f"PAY-{payment.reference_number}"
        if Transaction.objects.filter(reference_number=reference).exists():
            continue

        account = SavingsAccount.objects.filter(
            client_id=payment.loan.application.client_id
        ).order_by("id").first()

        if account:
            Transaction.objects.create(
                account=account,
                transaction_type="LOAN_REPAYMENT",
                amount=payment.amount,
                reference_number=reference,
                transaction_date=payment.payment_date,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("banking", "0006_notification"),
    ]

    operations = [
        migrations.AlterField(
            model_name="transaction",
            name="transaction_type",
            field=models.CharField(
                choices=[
                    ("DEPOSIT", "Deposit"),
                    ("WITHDRAWAL", "Withdrawal"),
                    ("LOAN_REPAYMENT", "Loan Repayment"),
                ],
                max_length=20,
            ),
        ),
        migrations.RunPython(
            create_existing_repayment_transactions,
            migrations.RunPython.noop,
        ),
    ]
