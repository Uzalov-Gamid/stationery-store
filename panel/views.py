"""Представления сотрудника. Все изменения остатков проходят через inventory."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from inventory import create_product, management_products, set_archived, update_product
from server import STAFF
from store import OrderError, get_order, open_store, pack_order
from .pictures import photo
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


@require_GET
@staff_page
def activity(request, db):
    # Заказы только добавляются и переходят из new в packed. Каждая правка
    # товара, в том числе продажа, увеличивает revision через триггер.
    counts = db.execute("""
        SELECT COUNT(*) AS orders, COUNT(*) FILTER (WHERE status='new') AS pending,
               (SELECT COALESCE(SUM(revision + 1), 0) FROM products) AS catalog
        FROM orders
    """).fetchone()
    return JsonResponse(dict(counts))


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
        rows.append(dict(p, image=photo(p["sku"]), price=money(p["selling_kopecks"]),
                         regular=money(p["price_kopecks"]), subtotal=money(subtotal)))
    return render(request, "report.html" if report else "catalog.html", {
        "revision": sum(p["revision"] + 1 for p in items),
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
        "product": product, "image": photo(product["sku"]) if product else "", "form": form, "categories": categories(rows),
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


@require_GET
@staff_page
def orders(request, db):
    # Список и состав выбранного заказа должны относиться к одному снимку базы.
    db.execute("BEGIN")
    rows = db.execute("""
        SELECT o.id, o.created_at, o.status, o.buyer_id, a.email,
               SUM(i.quantity * i.unit_price_kopecks) AS amount
        FROM orders o JOIN order_items i ON i.order_id = o.id
        LEFT JOIN accounts a ON a.user_id = o.buyer_id
        GROUP BY o.id
        ORDER BY o.status, CASE WHEN o.status = 'new' THEN o.id ELSE -o.id END
    """).fetchall()
    pending = sum(row["status"] == "new" for row in rows)
    tabs = [("all", "Все", len(rows)), ("new", "В работе", pending),
            ("packed", "Собраны", len(rows) - pending)]
    tab = request.GET.get("tab", "all")
    if tab not in ("new", "packed"):
        tab = "all"
    queue = [
        dict(row, total=money(row["amount"]),
             placed=datetime.fromisoformat(row["created_at"]).replace(tzinfo=UTC))
        for row in rows if tab == "all" or row["status"] == tab
    ]
    chosen = request.GET.get("order")
    selected = next((row for row in queue if str(row["id"]) == chosen), queue[0] if queue else None)
    if selected:
        order = get_order(db, STAFF, selected["id"])
        products = {p["id"]: p["sku"] for p in db.execute("SELECT id, sku FROM products")}
        selected["lines"] = [
            {"name": line.product_name, "sku": products[line.product_id],
             "image": photo(products[line.product_id]), "quantity": line.quantity,
             "price": money(line.unit_price_kopecks),
             "amount": money(line.quantity * line.unit_price_kopecks)}
            for line in order.items
        ]
    return render(request, "orders.html", {
        "queue": queue, "selected": selected, "tab": tab, "tabs": tabs,
        "demo": settings.DEMO, "pending": pending, "count": len(rows),
    })


@require_POST
@staff_page
def pack(request, db, pk):
    if pk >= 2**63:
        raise Http404
    try:
        pack_order(db, STAFF, pk)
    except OrderError as exc:
        raise Http404 from exc
    messages.success(request, f"Заказ № {pk:03} собран.")
    tab = "new" if request.POST.get("tab") == "new" else "all"
    return redirect(reverse("orders", query={"tab": tab}))
