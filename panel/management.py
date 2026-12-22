"""Покупатели и модерация отзывов в панели магазина."""

from datetime import UTC, datetime

from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from store import OrderError, set_customer_blocked, set_review_hidden
from .forms import money
from .pictures import photo
from .views import staff_page


def placed(value):
    return datetime.fromisoformat(value).replace(tzinfo=UTC) if value else None


def account(db, pk):
    if not 2 < pk < 2**63:
        raise Http404
    row = db.execute("SELECT user_id, email, blocked FROM accounts WHERE user_id = ?", (pk,)).fetchone()
    if not row:
        raise Http404
    return row


@require_GET
@staff_page
def customers(request, db):
    query = request.GET.get("q", "").strip()[:254]
    tab = request.GET.get("tab", "all")
    if tab not in ("active", "blocked"):
        tab = "all"
    # Считаем покупки и отзывы раздельно, иначе каждый отзыв умножит сумму заказа.
    rows = db.execute("""
        SELECT a.user_id, a.email, a.blocked, COUNT(DISTINCT o.id) AS purchases,
               MAX(o.created_at) AS latest, COALESCE(SUM(i.quantity*i.unit_price_kopecks), 0) AS total,
               (SELECT COUNT(*) FROM reviews r WHERE r.buyer_id = a.user_id) AS reviews
        FROM accounts a
        LEFT JOIN orders o ON o.buyer_id = a.user_id
        LEFT JOIN order_items i ON i.order_id = o.id
        GROUP BY a.user_id ORDER BY latest DESC, a.user_id DESC
    """).fetchall()
    blocked = sum(r["blocked"] for r in rows)
    tabs = [("all", "Все", len(rows)), ("active", "Активные", len(rows) - blocked),
            ("blocked", "Заблокированы", blocked)]
    customers = []
    for row in rows:
        if tab != "all" and bool(row["blocked"]) != (tab == "blocked"):
            continue
        if query.casefold() not in row["email"].casefold() and query.lstrip("#") != str(row["user_id"]):
            continue
        customers.append(dict(row, amount=money(row["total"]), last_order=placed(row["latest"])))
    return render(request, "customers.html", {
        "customers": customers, "query": query, "tabs": tabs, "tab": tab, "demo": settings.DEMO,
    })


@require_GET
@staff_page
def customer(request, db, pk):
    db.execute("BEGIN")
    buyer = account(db, pk)
    orders = db.execute("""
        SELECT o.id, o.created_at, o.status, SUM(i.quantity*i.unit_price_kopecks) AS total
        FROM orders o JOIN order_items i ON o.id = i.order_id
        WHERE o.buyer_id = ? GROUP BY o.id ORDER BY o.id DESC
    """, (pk,)).fetchall()
    reviews = db.execute("""
        SELECT r.product_id, p.name, r.rating, r.text, r.hidden
        FROM reviews r JOIN products p ON p.id = r.product_id
        WHERE r.buyer_id = ? ORDER BY r.created_at DESC, r.rowid DESC
    """, (pk,)).fetchall()
    return render(request, "customer.html", {
        "buyer": buyer, "orders": [dict(row, placed=placed(row["created_at"]), amount=money(row["total"]))
                                   for row in orders],
        "total": money(sum(row["total"] for row in orders)), "reviews": reviews, "demo": settings.DEMO,
    })


@require_POST
@staff_page
def access(request, db, pk, blocked=True):
    account(db, pk)
    try:
        set_customer_blocked(db, pk, blocked)
    except OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Доступ заблокирован." if blocked else "Доступ восстановлен.")
    return redirect("customer", pk=pk)


@require_GET
@staff_page
def reviews(request, db):
    query = request.GET.get("q", "").strip()[:254]
    rating = request.GET.get("rating", "")
    if rating not in ("1", "2", "3", "4", "5"):
        rating = ""
    tab = request.GET.get("tab", "all")
    if tab not in ("visible", "hidden"):
        tab = "all"
    rows = db.execute("""
        SELECT r.product_id, r.buyer_id, r.rating, r.text, r.created_at, r.hidden, r.revision,
               a.email, p.name, p.sku, p.archived
        FROM reviews r JOIN products p ON p.id = r.product_id
        LEFT JOIN accounts a ON a.user_id = r.buyer_id
        ORDER BY r.created_at DESC, r.rowid DESC
    """).fetchall()
    scope = ""
    if "buyer" in request.GET:
        buyer = request.GET["buyer"]
        rows = [r for r in rows if str(r["buyer_id"]) == buyer]
        scope = "Покупатель № " + buyer[:19]
    elif "product" in request.GET:
        product = request.GET["product"]
        rows = [r for r in rows if str(r["product_id"]) == product]
        scope = rows[0]["name"] if rows else "Товар № " + product[:19]
    hidden = sum(r["hidden"] for r in rows)
    tabs = [("all", "Все", len(rows)), ("visible", "Открытые", len(rows) - hidden),
            ("hidden", "Скрытые", hidden)]
    results = []
    for row in rows:
        if tab != "all" and bool(row["hidden"]) != (tab == "hidden"):
            continue
        if rating and str(row["rating"]) != rating:
            continue
        haystack = " ".join((row["email"] or "Гость", row["name"], row["sku"], row["text"]))
        if query.casefold() not in haystack.casefold():
            continue
        results.append(dict(row, placed=placed(row["created_at"]), image=photo(row["sku"])))
    return render(request, "reviews.html", {
        "reviews": results, "query": query, "scope": scope, "rating": rating, "tab": tab, "tabs": tabs, "demo": settings.DEMO,
    })


@require_POST
@staff_page
def moderate(request, db, product, buyer, hidden=True):
    if max(product, buyer) >= 2**63:
        raise Http404
    revision = request.POST.get("revision", "")
    try:
        if not revision.isascii() or not revision.isdecimal() or len(revision) > 18:
            raise OrderError("Обновите список отзывов.")
        set_review_hidden(db, product, buyer, int(revision), hidden)
    except OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Отзыв скрыт." if hidden else "Отзыв снова открыт.")
    filters = {k: request.GET[k][:254] for k in ("tab", "q", "rating", "buyer", "product") if request.GET.get(k)}
    return redirect(reverse("reviews", query=filters))
