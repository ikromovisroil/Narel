"""Qidiruv tizimlari uchun tayyor sahifa: /product/<slug>, /catalog, /catalog/<slug>.

Do'kon React'da (SPA) — serverdan keladigan index.html hamma sahifada bir xil edi: sarlavha, tavsif va
Product schema faqat JavaScript ishlagandan keyin paydo bo'lardi. Google JS'ni kechikib va har doim ham
ishlatmaydi, Yandex va ijtimoiy tarmoqlar umuman ishlatmaydi. Shuning uchun nginx bu sahifalarni Django'ga
uzatadi: Django frontend build'idagi index.html'ni oladi, <head> ga shu sahifaning title/description/
canonical/og/JSON-LD'sini, #root ichiga esa nom, narx, tavsif va havolalarni yozib qaytaradi.
React yuklanganda #root ichini o'zi chizadi — foydalanuvchi uchun hech narsa o'zgarmaydi.

index.html manbai: SHOP_INDEX_URL (serverda — nginx'ning ichki porti) yoki SHOP_INDEX_FILE (lokal build).
Olib bo'lmasa — 503; nginx bunday holda oddiy index.html'ni beradi (sayt baribir ishlaydi).
"""
import json
import os
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from django.utils.html import escape
from django.views.decorators.http import require_GET

from .models import Category, Product, is_placeholder_image

SITE_NAME = "Rendershop"
# Katalogdagi filtr/qidiruv natijalari alohida sahifa sifatida indekslanmaydi (frontend ham shunday qiladi)
FILTER_PARAMS = ("search", "discount", "is_hit", "is_new", "brand", "price_min", "price_max")
CATEGORY_PRODUCT_LINKS = 100


class IndexUnavailable(Exception):
    pass


# ---------- index.html ----------
_index_lock = threading.Lock()
_index = {"html": None, "modified": None}


def _index_file():
    return Path(os.getenv("SHOP_INDEX_FILE") or settings.BASE_DIR.parent / "frontend" / "dist" / "index.html")


def load_index_html():
    """Frontend build'idagi index.html. Har so'rovda nginx'dan shartli so'rov (If-Modified-Since):
    o'zgarmagan bo'lsa 304 — yangi deploy'dan keyin eski asset nomlari bilan qolib ketilmaydi."""
    url = os.getenv("SHOP_INDEX_URL")
    if not url:
        try:
            return _index_file().read_text(encoding="utf-8")
        except OSError as e:
            raise IndexUnavailable(str(e)) from e

    req = urllib.request.Request(url)
    if _index["html"] and _index["modified"]:
        req.add_header("If-Modified-Since", _index["modified"])
    try:
        with urllib.request.urlopen(req, timeout=2) as r:
            html = r.read().decode("utf-8")
            with _index_lock:
                _index.update(html=html, modified=r.headers.get("Last-Modified"))
            return html
    except urllib.error.HTTPError as e:
        if e.code == 304 and _index["html"]:
            return _index["html"]
        raise IndexUnavailable(f"{url}: {e.code}") from e
    except (urllib.error.URLError, OSError) as e:
        raise IndexUnavailable(f"{url}: {e}") from e


# ---------- yordamchilar ----------
_DROP_HEAD = re.compile(
    r'\s*(<title>.*?</title>'
    r'|<meta\s+name="(?:description|robots)"[^>]*>'
    r'|<meta\s+property="og:(?:title|description|image|type|url)"[^>]*>'
    r'|<link\s+rel="canonical"[^>]*>)',
    re.S | re.I,
)
_ROOT = re.compile(r'<div id="root">\s*</div>')


def _clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def shorten(text, n=160):
    c = _clean(text)
    return c if len(c) <= n else c[: n - 1].rstrip() + "…"


def price_text(value):
    return f"{int(value):,}".replace(",", " ") + " so'm"


def _base(request):
    return request.build_absolute_uri("/").rstrip("/")


def _abs(base, field):
    return base + field.url if field else ""


def _json_ld(data):
    # "</script>" JSON ichida kelsa teg yopilib qolmasin
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def render_page(request, *, title, description, path, body, json_ld=None, image="", og_type="website",
                noindex=False, status=200):
    try:
        html = load_index_html()
    except IndexUnavailable:
        return HttpResponse("index.html topilmadi", status=503, content_type="text/plain; charset=utf-8")

    base = _base(request)
    url = base + path
    full_title = f"{title} — {SITE_NAME}"
    desc = shorten(description)
    image = image or base + "/icon-512.png"
    head = [
        f"<title>{escape(full_title)}</title>",
        f'<meta name="description" content="{escape(desc)}" />',
        f'<meta name="robots" content="{"noindex, follow" if noindex else "index, follow"}" />',
        f'<link rel="canonical" href="{escape(url)}" />',
        f'<meta property="og:type" content="{og_type}" />',
        f'<meta property="og:title" content="{escape(full_title)}" />',
        f'<meta property="og:description" content="{escape(desc)}" />',
        f'<meta property="og:url" content="{escape(url)}" />',
        f'<meta property="og:image" content="{escape(image)}" />',
    ]
    if json_ld:
        # id frontend'dagi bilan bir xil — React sahifani chizganda shu skriptni almashtiradi
        head.append(f'<script type="application/ld+json" id="seo-jsonld" data-path="{escape(path)}">{_json_ld(json_ld)}</script>')

    html = _DROP_HEAD.sub("", html)
    html = html.replace("</head>", "    " + "\n    ".join(head) + "\n  </head>", 1)
    html = _ROOT.sub(lambda m: f'<div id="root">{body}</div>', html, count=1)
    resp = HttpResponse(html, status=status, content_type="text/html; charset=utf-8")
    resp["Cache-Control"] = "no-cache"
    return resp


def _crumbs_ld(base, items):
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": base + path}
            for i, (name, path) in enumerate(items, 1)
        ],
    }


def _crumbs_html(items):
    links = " › ".join(f'<a href="{escape(p)}">{escape(n)}</a>' for n, p in items[:-1])
    return f'<nav class="crumbs">{links} › {escape(items[-1][0])}</nav>'


def _category_chain(cat):
    chain = []
    while cat is not None:
        chain.insert(0, cat)
        cat = cat.parent
    return chain


def _visible_products():
    return Product.objects.alive().filter(is_active=True, category__deleted_at__isnull=True)


def product_description(p):
    if _clean(p.description):
        return p.description
    brand = f", {p.brand.name}" if p.brand else ""
    return f"{p.name} — {p.category.name}{brand}. " \
           f"Narxi {price_text(p.price)}. Toshkent bo'ylab yetkazib berish, muddatli to'lov. Rendershop'da sotib oling."


# ---------- sahifalar ----------
@require_GET
def product_page(request, slug):
    p = (_visible_products().select_related("category__parent__parent", "brand")
         .prefetch_related("images", "specs").filter(slug=slug).first())
    if p is None:
        return not_found_page(request)

    base = _base(request)
    path = f"/product/{p.slug}"
    images = [u for u in dict.fromkeys([_abs(base, p.image), *(_abs(base, i.image) for i in p.images.all())]) if u]
    crumbs = [("Bosh sahifa", "/"), ("Katalog", "/catalog")] \
        + [(c.name, f"/catalog/{c.slug}") for c in _category_chain(p.category)] + [(p.name, path)]
    description = product_description(p)

    offer = {
        "@type": "Offer",
        "url": base + path,
        "priceCurrency": "UZS",
        "price": str(int(p.price)),
        "availability": "https://schema.org/InStock" if p.stock > 0 else "https://schema.org/OutOfStock",
        "itemCondition": "https://schema.org/NewCondition",
        "seller": {"@type": "Organization", "name": SITE_NAME},
    }
    product_ld = {
        "@type": "Product",
        "name": p.name,
        # tasviriy rasm mahsulotning o'z surati emas — Google'ga berilmaydi
        "image": [u for u in images if not is_placeholder_image(u)],
        "description": _clean(description)[:5000],
        "category": p.category.name,
        "offers": offer,
    }
    if p.sku:
        product_ld["sku"] = p.sku
    if p.brand:
        product_ld["brand"] = {"@type": "Brand", "name": p.brand.name}
    json_ld = {"@context": "https://schema.org", "@graph": [product_ld, _crumbs_ld(base, crumbs)]}

    specs = "".join(f"<tr><th>{escape(s.name)}</th><td>{escape(s.value)}</td></tr>" for s in p.specs.all())
    body = "".join([
        _crumbs_html(crumbs),
        f"<h1>{escape(p.name)}</h1>",
        f'<p lang="ru">{escape(p.name_ru)}</p>' if p.name_ru and p.name_ru != p.name else "",
        f'<img src="{escape(images[0])}" alt="{escape(p.name)}" width="400" />' if images else "",
        f"<p><b>Narxi: {price_text(p.price)}</b>"
        + (f" <s>{price_text(p.old_price)}</s>" if p.old_price and p.old_price > p.price else "")
        + f" · {'Sotuvda bor' if p.stock > 0 else 'Sotuvda yo‘q'}</p>",
        f"<p>Brend: {escape(p.brand.name)}</p>" if p.brand else "",
        f"<p>{escape(_clean(p.description))}</p>" if _clean(p.description) else "",
        f"<table>{specs}</table>" if specs else "",
    ])
    return render_page(request, title=f"{p.name}: narxi va xususiyatlari", description=description, path=path,
                       body=body, json_ld=json_ld, image=images[0] if images else "", og_type="product")


@require_GET
def catalog_page(request, slug=None):
    base = _base(request)
    noindex = any(request.GET.get(k) for k in FILTER_PARAMS)
    if slug is None:
        cats = Category.objects.alive().filter(parent__isnull=True).order_by("order", "name")
        body = "".join([
            _crumbs_html([("Bosh sahifa", "/"), ("Katalog", "/catalog")]),
            "<h1>Katalog</h1><ul>",
            *(f'<li><a href="/catalog/{escape(c.slug)}">{escape(c.name)}</a></li>' for c in cats),
            "</ul>",
        ])
        return render_page(request, title="Katalog: elektronika va maishiy texnika",
                           description="Rendershop katalogi: noutbuklar, smartfonlar, kompyuter qismlari va maishiy "
                                       "texnika — narxlar, xususiyatlar, Toshkent bo'ylab yetkazib berish.",
                           path="/catalog", body=body, noindex=noindex)

    cat = Category.objects.alive().select_related("parent__parent").filter(slug=slug).first()
    if cat is None:
        return not_found_page(request)

    children = list(Category.objects.alive().filter(parent=cat).order_by("order", "name"))
    ids = [cat.id, *(c.id for c in children),
           *Category.objects.alive().filter(parent__in=children).values_list("id", flat=True)]
    qs = _visible_products().filter(category_id__in=ids)
    count = qs.count()
    products = list(qs.order_by("-stock", "-is_hit", "-created_at").values("name", "slug", "price")
                    [:CATEGORY_PRODUCT_LINKS])
    prices = [int(x["price"]) for x in products]

    path = f"/catalog/{cat.slug}"
    crumbs = [("Bosh sahifa", "/"), ("Katalog", "/catalog")] \
        + [(c.name, f"/catalog/{c.slug}") for c in _category_chain(cat)]
    from_price = f" {price_text(min(prices))}dan." if prices else "."
    description = (f"{cat.name} — {count} ta mahsulot, narxlar{from_price} Xususiyatlar, kafolat, muddatli to'lov "
                   f"va Toshkent bo'ylab yetkazib berish. Rendershop'da qulay narxda sotib oling.")
    body = "".join([
        _crumbs_html(crumbs),
        f"<h1>{escape(cat.name)}</h1>",
        f'<p lang="ru">{escape(cat.name_ru)}</p>' if cat.name_ru else "",
        f"<p>{escape(description)}</p>",
        "<ul>" + "".join(f'<li><a href="/catalog/{escape(c.slug)}">{escape(c.name)}</a></li>' for c in children)
        + "</ul>" if children else "",
        "<ul>" + "".join(f'<li><a href="/product/{escape(x["slug"])}">{escape(x["name"])}</a> — '
                         f'{price_text(x["price"])}</li>' for x in products) + "</ul>",
    ])
    json_ld = {"@context": "https://schema.org", **_crumbs_ld(base, crumbs)}
    return render_page(request, title=f"{cat.name} — narxlari, Toshkentda sotib olish",
                       description=description, path=path, body=body, json_ld=json_ld, noindex=noindex)


def not_found_page(request):
    """Yo'q mahsulot/kategoriya: React "topilmadi" deb chizadi, Google esa 404 ni ko'radi."""
    return render_page(request, title="Sahifa topilmadi", description="", path=request.path,
                       body="<h1>Sahifa topilmadi</h1>", noindex=True, status=404)
