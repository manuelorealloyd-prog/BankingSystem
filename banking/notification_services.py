
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.utils import timezone

from .audit_services import record_audit
from .models import Notification, RepaymentSchedule

User = get_user_model()


def _deliver_notification(
    recipient,
    subject,
    message,
    category,
    channel=Notification.EMAIL,
    actor=None,
    phone_number=None,
):
    today = timezone.localdate()

    existing = Notification.objects.filter(
        recipient=recipient,
        category=category,
        channel=channel,
        subject=subject,
        created_at__date=today,
    ).first()

    if existing:
        return None

    if channel == Notification.EMAIL and recipient.email:
        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(
                settings,
                "DEFAULT_FROM_EMAIL",
                "noreply@bankingsystem.local",
            ),
            recipient_list=[recipient.email],
            fail_silently=True,
        )

    if channel == Notification.SMS and phone_number:
        message = f"{message}\n\nSMS recipient: {phone_number}"

    notification = Notification.objects.create(
        recipient=recipient,
        channel=channel,
        category=category,
        subject=subject,
        message=message,
    )

    record_audit(
        user=actor or recipient,
        action="NOTIFICATION_SENT",
        details=(
            f"Notification #{notification.pk} "
            f"({category} via {channel}) created for "
            f"user={recipient.get_username()}."
        ),
    )

    return notification


def notify_loan_decision(application, actor=None):
    client = application.client
    user = client.user
    status_label = application.get_status_display()

    subject = f"Loan Application #{application.pk} {status_label}"

    email_message = (
        f"Hello {client.full_name},\n\n"
        f"Your loan application #{application.pk} for "
        f"₱{application.requested_amount} has been marked as "
        f"{status_label}.\n"
        f"Notes: {application.review_notes or 'None'}"
    )

    sms_message = (
        f"Loan application #{application.pk} has been "
        f"{status_label}. Amount: ₱{application.requested_amount}."
    )

    notifications = []

    email_notification = _deliver_notification(
        recipient=user,
        subject=subject,
        message=email_message,
        category=Notification.LOAN_APPROVAL,
        channel=Notification.EMAIL,
        actor=actor,
    )

    if email_notification:
        notifications.append(email_notification)

    sms_notification = _deliver_notification(
        recipient=user,
        subject=subject,
        message=sms_message,
        category=Notification.LOAN_APPROVAL,
        channel=Notification.SMS,
        actor=actor,
        phone_number=client.phone_number,
    )

    if sms_notification:
        notifications.append(sms_notification)

    return notifications


def send_due_date_reminders(days_ahead=3, actor=None):
    today = timezone.localdate()
    target_date = today + timedelta(days=days_ahead)

    upcoming_schedules = RepaymentSchedule.objects.select_related(
        "loan__application__client__user"
    ).filter(
        status=RepaymentSchedule.PENDING,
        due_date__gte=today,
        due_date__lte=target_date,
    )

    sent = []

    for schedule in upcoming_schedules:
        client = schedule.loan.application.client
        user = client.user

        remaining = schedule.amount_due - schedule.amount_paid

        subject = (
            f"Payment Reminder: Loan #{schedule.loan_id} "
            f"Installment #{schedule.installment_number}"
        )

        message = (
            f"Hello {client.full_name}, installment "
            f"#{schedule.installment_number} of ₱{remaining} "
            f"for Loan #{schedule.loan_id} is due on "
            f"{schedule.due_date}."
        )

        email_notification = _deliver_notification(
            recipient=user,
            subject=subject,
            message=message,
            category=Notification.DUE_DATE,
            channel=Notification.EMAIL,
            actor=actor,
        )

        if email_notification:
            sent.append(email_notification)

        sms_notification = _deliver_notification(
            recipient=user,
            subject=subject,
            message=message,
            category=Notification.PAYMENT_REMINDER,
            channel=Notification.SMS,
            actor=actor,
            phone_number=client.phone_number,
        )

        if sms_notification:
            sent.append(sms_notification)

    return sent


def notify_admins_overdue_loans(actor=None):
    today = timezone.localdate()

    overdue_schedules = RepaymentSchedule.objects.select_related(
        "loan__application__client"
    ).filter(
        due_date__lt=today,
    ).exclude(
        status=RepaymentSchedule.PAID,
    )

    if not overdue_schedules.exists():
        return []

    lines = [
        (
            f"- Loan #{schedule.loan_id} | "
            f"Client: {schedule.loan.application.client.full_name} | "
            f"Installment #{schedule.installment_number} | "
            f"Due: {schedule.due_date} | "
            f"Remaining: ₱{schedule.amount_due - schedule.amount_paid}"
        )
        for schedule in overdue_schedules
    ]

    summary = (
        "Overdue Loan Installments Detected:\n"
        + "\n".join(lines)
    )

    admins = User.objects.filter(
        is_active=True,
        is_staff=True,
    )

    sent = []

    for admin_user in admins:
        notification = _deliver_notification(
            recipient=admin_user,
            subject="Admin Alert: Overdue Loan Installments",
            message=summary,
            category=Notification.OVERDUE_LOAN,
            channel=Notification.SYSTEM,
            actor=actor,
        )

        if notification:
            sent.append(notification)

    return sent


def broadcast_system_update(title, message, actor=None):
    active_users = User.objects.filter(is_active=True)

    sent = []

    for user in active_users:
        notification = _deliver_notification(
            recipient=user,
            subject=f"System Update: {title}",
            message=message,
            category=Notification.SYSTEM_UPDATE,
            channel=Notification.SYSTEM,
            actor=actor,
        )

        if notification:
            sent.append(notification)

    return sent
