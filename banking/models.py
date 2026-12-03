
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Client(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="client_profile",
    )
    full_name = models.CharField(max_length=150)
    date_of_birth = models.DateField()
    address = models.TextField()
    phone_number = models.CharField(max_length=20)
    monthly_income = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    credit_score = models.PositiveIntegerField(
        default=650,
        validators=[MinValueValidator(300), MaxValueValidator(850)],
    )
    id_document = models.FileField(
        upload_to="client_ids/",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name


class SavingsAccount(models.Model):
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="savings_accounts",
    )
    account_number = models.CharField(max_length=20, unique=True)
    balance = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.account_number


class Transaction(models.Model):
    DEPOSIT = "DEPOSIT"
    WITHDRAWAL = "WITHDRAWAL"

    TRANSACTION_TYPES = [
        (DEPOSIT, "Deposit"),
        (WITHDRAWAL, "Withdrawal"),
    ]

    account = models.ForeignKey(
        SavingsAccount,
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    transaction_type = models.CharField(
        max_length=10,
        choices=TRANSACTION_TYPES,
    )
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    transaction_date = models.DateTimeField(auto_now_add=True)
    reference_number = models.CharField(max_length=40, unique=True)

    def __str__(self):
        return f"{self.transaction_type} - {self.reference_number}"


class LoanApplication(models.Model):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"

    APPLICATION_STATUSES = [
        (PENDING, "Pending"),
        (APPROVED, "Approved"),
        (REJECTED, "Rejected"),
    ]

    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="loan_applications",
    )
    requested_amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    purpose = models.TextField()
    term_months = models.PositiveIntegerField(
        default=12,
        validators=[MinValueValidator(1), MaxValueValidator(360)],
    )
    requirements_document = models.FileField(
        upload_to="loan_requirements/",
        blank=True,
        null=True,
    )
    status = models.CharField(
        max_length=10,
        choices=APPLICATION_STATUSES,
        default=PENDING,
    )
    application_date = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_loan_applications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    def __str__(self):
        return f"Loan Application #{self.pk}"


class Loan(models.Model):
    ACTIVE = "ACTIVE"
    PAID = "PAID"

    LOAN_STATUSES = [
        (ACTIVE, "Active"),
        (PAID, "Paid"),
    ]

    application = models.OneToOneField(
        LoanApplication,
        on_delete=models.PROTECT,
        related_name="loan",
    )
    principal = models.DecimalField(max_digits=15, decimal_places=2)
    annual_interest_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(100),
        ],
    )
    term_months = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(360),
        ],
    )
    outstanding_balance = models.DecimalField(
        max_digits=15,
        decimal_places=2,
    )
    status = models.CharField(
        max_length=10,
        choices=LOAN_STATUSES,
        default=ACTIVE,
    )
    disbursed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Loan #{self.pk}"


class RepaymentSchedule(models.Model):
    PENDING = "PENDING"
    PAID = "PAID"

    SCHEDULE_STATUSES = [
        (PENDING, "Pending"),
        (PAID, "Paid"),
    ]

    loan = models.ForeignKey(
        Loan,
        on_delete=models.PROTECT,
        related_name="repayment_schedule",
    )
    installment_number = models.PositiveIntegerField()
    due_date = models.DateField()
    principal_due = models.DecimalField(max_digits=15, decimal_places=2)
    interest_due = models.DecimalField(max_digits=15, decimal_places=2)
    amount_due = models.DecimalField(max_digits=15, decimal_places=2)
    amount_paid = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=0,
    )
    status = models.CharField(
        max_length=10,
        choices=SCHEDULE_STATUSES,
        default=PENDING,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["loan", "installment_number"],
                name="unique_loan_installment",
            )
        ]
        ordering = ["loan", "installment_number"]

    def __str__(self):
        return f"Loan #{self.loan_id} - Installment {self.installment_number}"


class LoanPayment(models.Model):
    loan = models.ForeignKey(
        Loan,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    schedule = models.ForeignKey(
        RepaymentSchedule,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    reference_number = models.CharField(max_length=40, unique=True)
    payment_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.reference_number


class AuditLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="banking_audit_logs",
    )
    action = models.CharField(max_length=100)
    details = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.action} - {self.timestamp}"


class Notification(models.Model):
    EMAIL = "EMAIL"
    SMS = "SMS"
    SYSTEM = "SYSTEM"

    CHANNEL_CHOICES = [
        (EMAIL, "Email"),
        (SMS, "SMS"),
        (SYSTEM, "System"),
    ]

    LOAN_APPROVAL = "LOAN_APPROVAL"
    DUE_DATE = "DUE_DATE"
    PAYMENT_REMINDER = "PAYMENT_REMINDER"
    OVERDUE_LOAN = "OVERDUE_LOAN"
    SYSTEM_UPDATE = "SYSTEM_UPDATE"

    CATEGORY_CHOICES = [
        (LOAN_APPROVAL, "Loan Approval"),
        (DUE_DATE, "Due Date"),
        (PAYMENT_REMINDER, "Payment Reminder"),
        (OVERDUE_LOAN, "Overdue Loan"),
        (SYSTEM_UPDATE, "System Update"),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    channel = models.CharField(
        max_length=16,
        choices=CHANNEL_CHOICES,
        default=EMAIL,
    )
    category = models.CharField(
        max_length=24,
        choices=CATEGORY_CHOICES,
        default=SYSTEM_UPDATE,
    )
    subject = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.channel}] {self.subject} -> {self.recipient}"


class MoneyTransfer(models.Model):
    BANK = "BANK"
    EWALLET = "EWALLET"
    SAVINGS = "SAVINGS"

    TRANSFER_TYPES = [
        (BANK, "Bank Transfer"),
        (EWALLET, "E-Wallet Transfer"),
        (SAVINGS, "Savings Account Transfer"),
    ]

    sender_account = models.ForeignKey(
        SavingsAccount,
        on_delete=models.PROTECT,
        related_name="sent_transfers",
    )
    recipient_account = models.ForeignKey(
        SavingsAccount,
        on_delete=models.PROTECT,
        related_name="received_transfers",
        null=True,
        blank=True,
    )
    transfer_type = models.CharField(
        max_length=10,
        choices=TRANSFER_TYPES,
    )
    recipient_name = models.CharField(max_length=150)
    recipient_account_number = models.CharField(max_length=50)
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    reference_number = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.transfer_type} - {self.reference_number}"


class DailyInterestPosting(models.Model):
    account = models.ForeignKey(
        SavingsAccount,
        on_delete=models.PROTECT,
        related_name="daily_interest_postings",
    )
    posting_date = models.DateField()
    opening_balance = models.DecimalField(
        max_digits=15,
        decimal_places=2,
    )
    annual_interest_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(100),
        ],
    )
    interest_amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    closing_balance = models.DecimalField(
        max_digits=15,
        decimal_places=2,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account", "posting_date"],
                name="unique_daily_interest_per_account",
            )
        ]
        ordering = ["-posting_date"]

    def __str__(self):
        return f"Interest for {self.account.account_number} - {self.posting_date}"


class DepositRequest(models.Model):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"

    STATUS_CHOICES = [
        (PENDING, "Pending"),
        (APPROVED, "Approved"),
        (REJECTED, "Rejected"),
    ]

    account = models.ForeignKey(
        SavingsAccount,
        on_delete=models.PROTECT,
        related_name="deposit_requests",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deposit_requests",
    )
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default=PENDING,
    )
    reference_number = models.CharField(
        max_length=40,
        unique=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_deposit_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Deposit Request - {self.reference_number}"
