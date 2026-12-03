from decimal import Decimal

from django import forms

from .models import Client, LoanApplication, SavingsAccount


class SavingsTransactionForm(forms.Form):
    account = forms.ModelChoiceField(
        queryset=SavingsAccount.objects.none(),
        empty_label="Select savings account",
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    amount = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=15,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "min": "0.01",
                "step": "0.01",
                "placeholder": "Enter amount",
            }
        ),
    )

    def __init__(self, *args, client=None, **kwargs):
        super().__init__(*args, **kwargs)

        if client is not None:
            self.fields["account"].queryset = (
                SavingsAccount.objects.filter(client=client)
            )


class ClientProfileForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = [
            "full_name",
            "date_of_birth",
            "address",
            "phone_number",
            "monthly_income",
            "credit_score",
            "id_document",
        ]
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control"}),
            "date_of_birth": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "phone_number": forms.TextInput(attrs={"class": "form-control"}),
            "monthly_income": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "min": "0",
                    "step": "0.01",
                }
            ),
            "credit_score": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "min": "300",
                    "max": "850",
                }
            ),
            "id_document": forms.ClearableFileInput(
                attrs={"class": "form-control"}
            ),
        }


class LoanApplicationForm(forms.ModelForm):
    requirements_document = forms.FileField(required=True, widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".pdf,.jpg,.jpeg,.png"}))

    class Meta:
        model = LoanApplication
        fields = ["requested_amount", "purpose", "term_months", "requirements_document"]
        widgets = {
            "requested_amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "min": "0.01",
                    "step": "0.01",
                    "placeholder": "Enter requested loan amount",
                }
            ),
            "term_months": forms.NumberInput(attrs={"class": "form-control", "min": "1", "max": "360"}),
            "purpose": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Describe the purpose of this loan",
                }
            ),
        }