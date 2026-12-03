from decimal import Decimal

from django import forms

from .models import MoneyTransfer, SavingsAccount


class MoneyTransferForm(forms.Form):
    sender_account = forms.ModelChoiceField(
        queryset=SavingsAccount.objects.none(),
        label="Source Savings Account",
        empty_label="Select your savings account",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )

    transfer_type = forms.ChoiceField(
        choices=MoneyTransfer.TRANSFER_TYPES,
        label="Transfer Method",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )

    recipient_name = forms.CharField(
        max_length=150,
        label="Recipient Name",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter recipient name",
            }
        ),
    )

    recipient_account_number = forms.CharField(
        max_length=50,
        label="Recipient Account Number",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter recipient account number",
            }
        ),
    )

    amount = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=15,
        decimal_places=2,
        label="Amount (PHP)",
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "min": "0.01",
                "step": "0.01",
                "placeholder": "Enter transfer amount",
            }
        ),
    )

    def __init__(self, *args, client=None, **kwargs):
        super().__init__(*args, **kwargs)

        if client is not None:
            self.fields["sender_account"].queryset = (
                SavingsAccount.objects.filter(
                    client=client
                ).order_by("id")
            )