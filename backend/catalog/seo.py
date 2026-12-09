"""Qidiruv tizimlari (Google, Yandex) uchun: /robots.txt va /sitemap.xml.

nginx bu ikki manzilni Django'ga uzatadi. Sitemap har so'rovda bazadan yig'iladi —
yangi mahsulot yoki kategoriya qo'shilsa, avtomatik ro'yxatga tushadi.
"""
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from .models import Category, Product, is_placeholder_image

# Shaxsiy sahifalar qidiruvga kirmaydi. /api/ yopilmaydi: Google sahifani chizishda undan ma'lumot oladi.
ROBOTS_DISALLOW = ["/seller/", "/cart", "/checkout", "/login", "/orders", "/profile", "/favorites"]


def _base(request):
    return request.build_absolute_uri("/").rstrip("/")


@require_GET
@cache_control(public=True, max_age=3600)
def robots_txt(request):
    lines = ["User-agent: *", *(f"Disallow: {p}" for p in ROBOTS_DISALLOW), "",
             f"Sitemap: {_base(request)}/sitemap.xml", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


@require_GET
@cache_control(public=True, max_age=3600)
def sitemap_xml(request):
    base = _base(request)
    urls = [(f"{base}/", None, "daily", "1.0"), (f"{base}/catalog", None, "daily", "0.8")]
    for slug in Category.objects.alive().values_list("slug", flat=True):
        urls.append((f"{base}/catalog/{slug}", None, "daily", "0.7"))
    products = (Product.objects.alive().filter(is_active=True, category__deleted_at__isnull=True)
                .order_by("-updated_at").values_list("slug", "updated_at")[:45000])
    for slug, updated in products:
        urls.append((f"{base}/product/{slug}", updated, "weekly", "0.6"))
    urls.append((f"{base}/oferta", None, "yearly", "0.1"))

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, freq, prio in urls:
        out.append("<url><loc>" + escape(loc) + "</loc>"
                   + (f"<lastmod>{lastmod.date().isoformat()}</lastmod>" if lastmod else "")
                   + f"<changefreq>{freq}</changefreq><priority>{prio}</priority></url>")
    out.append("</urlset>")
    return HttpResponse("\n".join(out), content_type="application/xml; charset=utf-8")


@require_GET
@cache_control(public=True, max_age=3600)
def google_merchant_feed(request):
    """Google Merchant Center uchun barcha faol mahsulotlar (RSS 2.0, g: maydonlari).
    Merchant Center → Mahsulotlar → Manbalar → "Fayl / Rejalashtirilgan yuklab olish" ga
    https://<domen>/google-merchant.xml qo'yiladi — Google uni har kuni o'zi yangilab oladi."""
    from .prerender import product_description, shorten

    base = _base(request)
    products = (Product.objects.alive().filter(is_active=True, category__deleted_at__isnull=True)
                .select_related("category__parent__parent", "brand").prefetch_related("images")
                .order_by("id"))

    def tag(name, value):
        return f"<g:{name}>{escape(str(value))}</g:{name}>"

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>',
           f"<title>Rendershop</title><link>{escape(base)}/</link>",
           "<description>Rendershop — elektronika va maishiy texnika</description>"]
    for p in products.iterator(chunk_size=500):
        images = [base + f.url for f in [p.image, *(i.image for i in p.images.all())]
                  if f and not is_placeholder_image(f.name)]
        if not images:
            continue  # Google rasmsiz (yoki faqat tasviriy rasmli) mahsulotni qabul qilmaydi
        chain, c = [], p.category
        while c is not None:
            chain.insert(0, c.name)
            c = c.parent
        item = [
            tag("id", p.id),
            tag("title", p.name[:150]),
            tag("description", shorten(product_description(p), 5000)),
            tag("link", f"{base}/product/{p.slug}"),
            tag("image_link", images[0]),
            *(tag("additional_image_link", u) for u in list(dict.fromkeys(images[1:]))[:10]),
            tag("availability", "in_stock" if p.stock > 0 else "out_of_stock"),
            tag("condition", "new"),
            tag("product_type", " > ".join(chain)),
        ]
        if p.old_price and p.old_price > p.price:
            item += [tag("price", f"{int(p.old_price)} UZS"), tag("sale_price", f"{int(p.price)} UZS")]
        else:
            item.append(tag("price", f"{int(p.price)} UZS"))
        if p.brand:
            item.append(tag("brand", p.brand.name))
        # Shtrix-kod (GTIN) bazada yo'q — Google'ga shuni aytamiz, aks holda ogohlantirish beradi
        item.append(tag("identifier_exists", "no"))
        out.append("<item>" + "".join(item) + "</item>")
    out.append("</channel></rss>")
    return HttpResponse("\n".join(out), content_type="application/xml; charset=utf-8")
