"""Представления сотрудника. Все изменения остатков проходят через inventory."""

import sqlite3
from contextlib import closing
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from inventory import create_product, management_products, set_archived, update_product
from store import OrderError, open_store
from .forms import ProductForm, money


def staff_page(view):
    @never_cache
    @user_passes_test(lambda user: user.is_active and user.is_staff)
    @wraps(view)
    def protected(request, *args, **kwargs):
        try:
            with closing(open_store(settings.STORE)) as db:
                return view(request, db, *args, **kwargs)
        except sqlite3.OperationalError:
            return render(request, "unavailable.html", status=503)
    return protected


def find_product(rows, pk):
    for row in rows:
        if row["id"] == pk:
            return row
    raise Http404


def categories(rows):
    return sorted({row["category"] for row in rows if row["category"]}, key=str.casefold)


@require_GET
@staff_page
def catalog(request, db, report=False):
    items = management_products(db)
    query = request.GET.get("q", "").strip()[:160]
    category = request.GET.get("category", "")
    active = [p for p in items if not p["archived"]]
    groups = {"active": active, "low": [p for p in active if 0 < p["stock"] <= 5],
              "empty": [p for p in active if not p["stock"]],
              "archive": [p for p in items if p["archived"]]}
    labels = {"active": "Каталог", "low": "Мало", "empty": "Нет в наличии", "archive": "Архив"}
    tab = request.GET.get("tab", "active")
    if tab not in groups:
        tab = "active"
    rows = []
    total = units = 0
    for p in reversed(groups[tab]):
        if category and category != p["category"]:
            continue
        if query.casefold() not in " ".join(p[k] for k in ("name", "sku", "brand", "category")).casefold():
            continue
        subtotal = p["stock"] * p["selling_kopecks"]
        total += subtotal
        units += p["stock"]
        rows.append(dict(p, price=money(p["selling_kopecks"]),
                         regular=money(p["price_kopecks"]), subtotal=money(subtotal)))
    return render(request, "report.html" if report else "catalog.html", {
        "rows": rows, "query": query, "category": category, "categories": categories(items),
        "tab": tab, "label": labels[tab], "total": money(total), "units": units,
        "tabs": [(k, labels[k], len(v)) for k, v in groups.items()],
        "now": timezone.localtime(), "demo": settings.DEMO,
    })


@require_http_methods(["GET", "POST"])
@staff_page
def edit(request, db, pk=None):
    rows = management_products(db)
    product = find_product(rows, pk) if pk is not None else None
    if product and product["archived"]:
        messages.error(request, "Сначала верните товар из архива.")
        return redirect("/?tab=archive")
    form = ProductForm(request.POST if request.method == "POST" else None, product=product)
    if form.is_valid():
        values = form.values()
        try:
            if product:
                values.pop("sku")
                update_product(db, pk, form.cleaned_data["revision"], **values)
            else:
                create_product(db, **values)
        except OrderError as exc:
            form.add_error(None, str(exc))
        else:
            action = "обновлён" if product else "добавлен"
            messages.success(request, f"Товар «{values['name']}» {action}.")
            return redirect("catalog")
    return render(request, "edit.html", {
        "product": product, "form": form, "categories": categories(rows),
        "conflict": product and form.is_bound and form.cleaned_data.get("revision") != product["revision"],
        "sale": product and product["price_kopecks"] != product["selling_kopecks"],
        "demo": settings.DEMO,
    })


@require_POST
@staff_page
def archive(request, db, pk, archived=True):
    try:
        version = request.POST.get("revision", "")
        if not version.isascii() or not version.isdecimal() or len(version) > 18 or pk >= 2**63:
            raise OrderError("Обновите список товаров.")
        set_archived(db, pk, int(version), archived)
    except OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Товар снят с продажи и помещён в архив." if archived
                         else "Товар восстановлен в каталоге.")
    return redirect("catalog")
