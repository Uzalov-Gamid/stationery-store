from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError


class StaffLogin(AuthenticationForm):
    error_messages = {"invalid_login": "Проверьте имя и пароль сотрудника.",
                      "inactive": "Доступ приостановлен."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.pop("autofocus", None)
        self.fields["password"].widget.attrs["autofocus"] = True

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError("Вход доступен только сотрудникам.")


class ProductForm(forms.Form):
    sku = forms.RegexField(r"^[A-Za-z0-9_-]+$", label="Артикул", max_length=40,
                           error_messages={"invalid": "Используйте латиницу, цифры, дефис или знак подчёркивания."})
    name = forms.CharField(label="Название", max_length=160)
    category = forms.CharField(label="Категория", max_length=80,
                               widget=forms.TextInput(attrs={"list": "categories"}))
    brand = forms.CharField(label="Бренд", required=False, max_length=80)
    price = forms.DecimalField(label="Цена, ₽", decimal_places=2, max_digits=9, min_value=0,
                               widget=forms.TextInput(attrs={"inputmode": "decimal", "placeholder": "0,00"}))
    stock = forms.IntegerField(label="Остаток, шт.", min_value=0, max_value=999999)
    description = forms.CharField(label="Описание", max_length=3000, required=False,
                                  widget=forms.Textarea(attrs={"rows": 4}))
    revision = forms.IntegerField(min_value=0, required=False, widget=forms.HiddenInput)

    def __init__(self, data=None, *, product=None):
        initial = {}
        if product:
            initial = dict(product, price=money(product["price_kopecks"]))
        if data is not None:
            data = data.copy()
            data["price"] = data.get("price", "").replace(",", ".")
        super().__init__(data, initial=initial)
        if product:
            self.fields["sku"].disabled = True
            self.fields["revision"].required = True

    def values(self):
        values = self.cleaned_data.copy()
        values["price_kopecks"] = int(values.pop("price") * 100)
        values.pop("revision")
        return values


def money(kopecks):
    return f"{kopecks // 100},{kopecks % 100:02d}"
