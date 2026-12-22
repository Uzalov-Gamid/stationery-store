"""Миниатюры по артикулам витрины. Панель не зависит от Qt."""

import json
from hashlib import sha256
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_GET

ROOT = settings.HERE.parent
PRODUCTS = {p["sku"]: p for p in json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))}


def photo(sku):
    return f"/pictures/{sku}/" if sku in PRODUCTS else ""


@require_GET
def picture(request, sku):
    product = PRODUCTS.get(sku)
    if not product:
        raise Http404
    url = product["image"]
    if not url:
        return FileResponse((ROOT / "assets" / f"{product['id']}.svg").open("rb"),
                            content_type="image/svg+xml")
    if not url.startswith("https://cdn.shopify.com/"):
        raise Http404
    # На Mac используем уже загруженную фотографию из кэша витрины.
    cache = Path.home() / "Library/Caches/StationeryStore/catalog"
    file = cache / (sha256(url.encode()).hexdigest() + ".img")
    if file.is_file() and not file.is_symlink():
        with file.open("rb") as stream:
            head = stream.read(12)
        for signature, fmt in ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG", "png"), (b"RIFF", "webp")):
            if head.startswith(signature):
                return FileResponse(file.open("rb"), content_type="image/" + fmt)
    return redirect(url)
