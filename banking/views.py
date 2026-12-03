
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    ClientProfileForm,
    LoanApplicationForm,
    SavingsTransactionForm,
)
from .loan_services import (
    evaluate_loan_eligibility,
    generate_loan_agreement_pdf,
    make_loan_payment,
    review_loan,
)
from .models import (
    AuditLog,
    Client,
    DepositRequest,
    DailyInterestPosting,
    Loan,
    LoanApplication,
    Notification,
    RepaymentSchedule,
    SavingsAccount,
    Transaction,
)
from .savings_services import (
    request_cash_deposit,
    review_cash_deposit,
    withdraw_savings,
)

User = get_user_model()


def _get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")

    if forwarded:
        return forwarded.split(",")[0].strip()

    return request.META.get("REMOTE_ADDR")


def _is_staff_user(user):
    return user.is_authenticated and user.is_staff


def _loan_dashboard_redirect():
    response = redirect("customer_dashboard")
    response["Location"] += "#loan-repayments"
    return response


@login_required
def landing_redirect(request):
    if request.user.is_staff:
        return redirect("staff_console")

    return redirect("customer_dashboard")


@login_required
def customer_dashboard(request):
    client = Client.objects.filter(user=request.user).first()

    notifications = Notification.objects.filter(
        recipient=request.user
    ).order_by("-created_at")[:10]

    if client is None:
        return render(
            request,
            "banking/dashboard.html",
            {
                "client": None,
                "savings_accounts": [],
                "recent_transactions": [],
                "loan_applications": [],
                "loans": [],
                "active_loans": [],
                "paid_loans": [],
                "total_balance": 0,
                "daily_interest_rate": None,
                "daily_interest_annual_rate": None,
                "notifications": notifications,
            },
        )

    savings_accounts = SavingsAccount.objects.filter(
        client=client
    ).order_by("id")

    if not savings_accounts.exists():
        import secrets

        account_number = "1" + "".join(
            secrets.choice("0123456789") for _ in range(9)
        )

        while SavingsAccount.objects.filter(
            account_number=account_number
        ).exists():
            account_number = "1" + "".join(
                secrets.choice("0123456789") for _ in range(9)
            )

        SavingsAccount.objects.create(
            client=client,
            account_number=account_number,
            balance=Decimal("0.00"),
        )

        savings_accounts = SavingsAccount.objects.filter(
            client=client
        ).order_by("id")

    recent_transactions = Transaction.objects.filter(
        account__client=client
    ).select_related("account").order_by("-transaction_date")[:10]

    loan_applications = LoanApplication.objects.filter(
        client=client
    ).order_by("-application_date")

    loans = Loan.objects.filter(
        application__client=client
    ).select_related(
        "application"
    ).prefetch_related(
        "repayment_schedule"
    ).order_by("-disbursed_at")

    active_loans = loans.filter(
        status=Loan.ACTIVE
    )

    paid_loans = loans.filter(
        status=Loan.PAID
    )

    total_balance = sum(
        (account.balance for account in savings_accounts),
        start=Decimal("0.00"),
    )

    latest_interest_posting = DailyInterestPosting.objects.filter(
        account__client=client
    ).order_by("-posting_date", "-created_at").first()

    daily_interest_rate = None
    daily_interest_annual_rate = None

    if latest_interest_posting:
        daily_interest_annual_rate = (
            latest_interest_posting.annual_interest_rate
        )
        daily_interest_rate = (
            daily_interest_annual_rate / Decimal("365")
        ).quantize(Decimal("0.0001"))

    return render(
        request,
        "banking/dashboard.html",
        {
            "client": client,
            "savings_accounts": savings_accounts,
            "recent_transactions": recent_transactions,
            "loan_applications": loan_applications,
            "loans": loans,
            "active_loans": active_loans,
            "paid_loans": paid_loans,
            "total_balance": total_balance,
            "daily_interest_rate": daily_interest_rate,
            "daily_interest_annual_rate": daily_interest_annual_rate,
            "notifications": notifications,
        },
    )


@login_required
@require_POST
def pay_loan_installment(request, schedule_id):
    schedule = get_object_or_404(
        RepaymentSchedule.objects.select_related(
            "loan__application__client__user"
        ),
        pk=schedule_id,
    )

    borrower_user = schedule.loan.application.client.user

    if not (request.user.is_staff or borrower_user == request.user):
        messages.error(
            request,
            "You are not authorized to pay this installment.",
        )
        return _loan_dashboard_redirect()

    raw_amount = request.POST.get("amount", "").strip()

    try:
        amount = Decimal(raw_amount)
    except (InvalidOperation, TypeError):
        messages.error(request, "Enter a valid payment amount.")
        return _loan_dashboard_redirect()

    try:
        make_loan_payment(
            schedule_id=schedule.pk,
            amount=amount,
            user=request.user,
        )

        messages.success(
            request,
            f"Installment #{schedule.installment_number} "
            f"for Loan #{schedule.loan_id} paid successfully.",
        )

    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))

    return _loan_dashboard_redirect()


@login_required
def savings_transaction_view(request, transaction_type):
    if transaction_type not in ("deposit", "withdraw"):
        messages.error(request, "Invalid transaction type.")
        return redirect("customer_dashboard")

    client = Client.objects.filter(user=request.user).first()

    if client is None:
        messages.error(
            request,
            "Your customer profile was not found.",
        )
        return redirect("customer_dashboard")

    form = SavingsTransactionForm(
        request.POST or None,
        client=client,
    )

    if request.method == "POST" and form.is_valid():
        account = form.cleaned_data["account"]
        amount = form.cleaned_data["amount"]

        try:
            if transaction_type == "deposit":
                deposit_request = request_cash_deposit(
                    account_id=account.pk,
                    amount=amount,
                    user=request.user,
                    ip_address=_get_client_ip(request),
                )

                messages.success(
                    request,
                    (
                        f"Your cash deposit request of ₱{amount:,.2f} "
                        f"was submitted. Reference: "
                        f"{deposit_request.reference_number}. "
                        "Your balance will update after staff approval."
                    ),
                )

            else:
                withdraw_savings(
                    account_id=account.pk,
                    amount=amount,
                    user=request.user,
                    ip_address=_get_client_ip(request),
                )

                messages.success(
                    request,
                    f"Withdrawal of ₱{amount:,.2f} successful. "
                    "Your savings balance has been updated.",
                )

            return redirect("customer_dashboard")

        except ValidationError as error:
            form.add_error(None, "; ".join(error.messages))

        except SavingsAccount.DoesNotExist:
            form.add_error(
                None,
                "The selected account was not found.",
            )

    return render(
        request,
        "banking/transaction.html",
        {
            "form": form,
            "transaction_type": transaction_type,
            "page_title": (
                "Request Cash Deposit"
                if transaction_type == "deposit"
                else "Withdraw Money"
            ),
        },
    )


@login_required
def client_profile_view(request):
    client = Client.objects.filter(user=request.user).first()

    form = ClientProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=client,
    )

    if request.method == "POST" and form.is_valid():
        saved_client = form.save(commit=False)

        if saved_client.user_id is None:
            saved_client.user = request.user

        saved_client.save()

        if not SavingsAccount.objects.filter(
            client=saved_client
        ).exists():
            import secrets

            account_number = "1" + "".join(
                secrets.choice("0123456789") for _ in range(9)
            )

            while SavingsAccount.objects.filter(
                account_number=account_number
            ).exists():
                account_number = "1" + "".join(
                    secrets.choice("0123456789")
                    for _ in range(9)
                )

            SavingsAccount.objects.create(
                client=saved_client,
                account_number=account_number,
                balance=Decimal("0.00"),
            )

        AuditLog.objects.create(
            user=request.user,
            action="CLIENT_PROFILE_UPDATED",
            details=(
                f"Updated profile/ID for client "
                f"{saved_client.full_name} "
                f"(ID={saved_client.pk})"
            ),
            ip_address=_get_client_ip(request),
        )

        messages.success(
            request,
            "Client profile and ID document saved.",
        )

        return redirect("customer_dashboard")

    return render(
        request,
        "banking/profile_form.html",
        {
            "form": form,
            "client": client,
            "page_title": "Client Profile & ID Document",
        },
    )


@login_required
def loan_apply_view(request):
    client = Client.objects.filter(user=request.user).first()

    if client is None:
        messages.error(
            request,
            "Please complete your client profile before applying for a loan.",
        )
        return redirect("client_profile")

    form = LoanApplicationForm(
        request.POST or None,
        request.FILES or None,
    )

    if request.method == "POST" and form.is_valid():
        eligibility = evaluate_loan_eligibility(
            client,
            form.cleaned_data["requested_amount"],
        )

        if not eligibility["eligible"]:
            form.add_error(
                None,
                "You are not currently eligible for this loan: "
                + " ".join(eligibility["reasons"]),
            )
        else:
            application = form.save(commit=False)
            application.client = client
            application.save()

            AuditLog.objects.create(
                user=request.user,
                action="LOAN_APPLICATION_SUBMITTED",
                details=(
                    f"Submitted loan application #{application.pk} "
                    f"for {application.requested_amount} "
                    f"(Term: {application.term_months} months). "
                    "Eligibility check passed."
                ),
                ip_address=_get_client_ip(request),
            )

            messages.success(
                request,
                f"Loan application #{application.pk} submitted for staff review.",
            )

            return redirect("customer_dashboard")

    return render(
        request,
        "banking/loan_apply.html",
        {
            "form": form,
            "client": client,
            "page_title": "Apply for a Loan",
        },
    )


@login_required
def loan_agreement_pdf_view(request, loan_id):
    loan = get_object_or_404(
        Loan.objects.select_related("application__client__user"),
        pk=loan_id,
    )

    borrower_user = loan.application.client.user

    if not (request.user.is_staff or borrower_user == request.user):
        return HttpResponseForbidden(
            "You do not have permission to view this agreement."
        )

    if loan.application.status != LoanApplication.APPROVED:
        messages.error(
            request,
            "Loan agreement PDF is only available for approved loan applications.",
        )
        return redirect("customer_dashboard")

    pdf_bytes = generate_loan_agreement_pdf(loan)

    AuditLog.objects.create(
        user=request.user,
        action="LOAN_AGREEMENT_PDF_DOWNLOADED",
        details=f"Downloaded loan agreement PDF for Loan #{loan.pk}",
        ip_address=_get_client_ip(request),
    )

    response = HttpResponse(
        pdf_bytes,
        content_type="application/pdf",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="loan_agreement_{loan.pk}.pdf"'
    )

    return response


@user_passes_test(_is_staff_user, login_url="/accounts/login/")
def staff_console_view(request):
    if request.method == "POST":
        action_type = request.POST.get("action_type", "").strip()

        admin_only_actions = {
            "create_user",
            "update_user",
            "toggle_user_active",
        }

        if (
            action_type in admin_only_actions
            and not request.user.is_superuser
        ):
            messages.error(
                request,
                "Only administrators can manage user accounts.",
            )
            return redirect("staff_console")

        if action_type == "review_loan":
            app_id = request.POST.get("application_id")
            decision = request.POST.get("decision", "").strip().upper()
            notes = request.POST.get("review_notes", "").strip()

            application = get_object_or_404(
                LoanApplication,
                pk=app_id,
            )

            try:
                review_loan(
                    application_id=application.pk,
                    reviewer=request.user,
                    decision=decision,
                    notes=notes,
                )

                messages.success(
                    request,
                    f"Loan Application #{application.pk} marked as {decision}.",
                )

            except ValidationError as error:
                messages.error(request, "; ".join(error.messages))

        elif action_type == "review_deposit":
            deposit_id = request.POST.get("deposit_id")
            decision = request.POST.get("decision", "").strip().upper()
            notes = request.POST.get("review_notes", "").strip()

            try:
                deposit_request, result_message = review_cash_deposit(
                    request_id=deposit_id,
                    reviewer=request.user,
                    decision=decision,
                    notes=notes,
                    ip_address=_get_client_ip(request),
                )

                messages.success(request, result_message)

            except DepositRequest.DoesNotExist:
                messages.error(request, "Deposit request not found.")

            except ValidationError as error:
                messages.error(request, "; ".join(error.messages))

        elif action_type == "toggle_user_active":
            target_user = get_object_or_404(
                User,
                pk=request.POST.get("user_id"),
            )

            if target_user.pk == request.user.pk:
                messages.error(
                    request,
                    "You cannot deactivate your own active session.",
                )

            else:
                target_user.is_active = not target_user.is_active
                target_user.save(
                    update_fields=["is_active"]
                )

                status_label = (
                    "activated"
                    if target_user.is_active
                    else "deactivated"
                )

                AuditLog.objects.create(
                    user=request.user,
                    action="USER_STATUS_UPDATED",
                    details=(
                        f"User '{target_user.username}' "
                        f"(ID={target_user.pk}) {status_label}."
                    ),
                    ip_address=_get_client_ip(request),
                )

                messages.success(
                    request,
                    f"User '{target_user.username}' {status_label}.",
                )

        elif action_type == "update_user":
            target_user = get_object_or_404(
                User,
                pk=request.POST.get("user_id"),
            )

            new_username = request.POST.get(
                "username",
                "",
            ).strip()

            new_email = request.POST.get(
                "email",
                "",
            ).strip()

            username_taken = User.objects.filter(
                username=new_username
            ).exclude(
                pk=target_user.pk
            ).exists()

            if not new_username:
                messages.error(
                    request,
                    "Username cannot be empty.",
                )

            elif username_taken:
                messages.error(
                    request,
                    "That username is already in use.",
                )

            else:
                old_username = target_user.username
                old_email = target_user.email

                target_user.username = new_username
                target_user.email = new_email

                target_user.save(
                    update_fields=[
                        "username",
                        "email",
                    ]
                )

                AuditLog.objects.create(
                    user=request.user,
                    action="USER_DETAILS_UPDATED",
                    details=(
                        f"Updated user ID {target_user.pk}: "
                        f"username '{old_username}' -> '{new_username}', "
                        f"email '{old_email}' -> '{new_email}'."
                    ),
                    ip_address=_get_client_ip(request),
                )

                messages.success(
                    request,
                    f"User '{new_username}' details updated.",
                )

        elif action_type == "create_user":
            username = request.POST.get(
                "username",
                "",
            ).strip()

            email = request.POST.get(
                "email",
                "",
            ).strip()

            password = request.POST.get(
                "password",
                "",
            ).strip()

            role = request.POST.get(
                "role",
                "borrower",
            ).strip()

            if not username or not password:
                messages.error(
                    request,
                    "Username and password are required to create a user.",
                )

            elif role not in (
                "borrower",
                "staff",
                "admin",
            ):
                messages.error(
                    request,
                    "Invalid user role.",
                )

            elif User.objects.filter(
                username=username
            ).exists():
                messages.error(
                    request,
                    f"Username '{username}' already exists.",
                )

            else:
                new_user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    is_staff=role in ("staff", "admin"),
                    is_superuser=role == "admin",
                )

                AuditLog.objects.create(
                    user=request.user,
                    action="USER_CREATED",
                    details=(
                        f"Created user '{new_user.username}' "
                        f"(ID={new_user.pk}, role={role})."
                    ),
                    ip_address=_get_client_ip(request),
                )

                messages.success(
                    request,
                    f"User '{new_user.username}' created "
                    f"with role '{role}'.",
                )

        return redirect("staff_console")

    pending_applications = (
        LoanApplication.objects.select_related(
            "client",
            "client__user",
        )
        .filter(status=LoanApplication.PENDING)
        .order_by("application_date")
    )

    pending_deposits = (
        DepositRequest.objects.select_related(
            "account",
            "account__client",
            "account__client__user",
            "requested_by",
        )
        .filter(status=DepositRequest.PENDING)
        .order_by("created_at")
    )

    users = User.objects.order_by("username")[:50]

    audit_logs = AuditLog.objects.select_related(
        "user"
    ).order_by("-timestamp")[:50]

    return render(
        request,
        "banking/staff_console.html",
        {
            "pending_applications": pending_applications,
            "pending_deposits": pending_deposits,
            "users": users,
            "audit_logs": audit_logs,
        },
    )
