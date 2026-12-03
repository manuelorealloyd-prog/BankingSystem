from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render

from .models import Client
from .transfer_forms import MoneyTransferForm
from .savings_services import make_money_transfer


def get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")

    if forwarded:
        return forwarded.split(",")[0].strip()

    return request.META.get("REMOTE_ADDR")


@login_required
def transfer_money_view(request):
    client = Client.objects.filter(
        user=request.user
    ).first()

    if client is None:
        messages.error(
            request,
            "You need a client profile before making a transfer.",
        )
        return redirect("customer_dashboard")

    form = MoneyTransferForm(
        request.POST or None,
        client=client,
    )

    if request.method == "POST" and form.is_valid():
        sender_account = form.cleaned_data["sender_account"]

        try:
            transfer = make_money_transfer(
                sender_account_id=sender_account.pk,
                amount=form.cleaned_data["amount"],
                transfer_type=form.cleaned_data["transfer_type"],
                recipient_name=form.cleaned_data["recipient_name"],
                recipient_account_number=form.cleaned_data[
                    "recipient_account_number"
                ],
                user=request.user,
                ip_address=get_client_ip(request),
            )

            messages.success(
                request,
                (
                    "Transfer recorded successfully. "
                    f"Reference number: {transfer.reference_number}"
                ),
            )

            return redirect("customer_dashboard")

        except ValidationError as error:
            form.add_error(None, "; ".join(error.messages))

        except Exception:
            form.add_error(
                None,
                "The transfer could not be completed. Please try again.",
            )

    return render(
        request,
        "banking/transfer.html",
        {
            "form": form,
            "page_title": "Transfer Money",
        },
    )