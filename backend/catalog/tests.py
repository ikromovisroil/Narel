from rest_framework.test import APITestCase

from .i18n import to_latin
from .models import Banner, Brand, Category, Product, ProductSpec


class CyrillicSearchHelperTests(APITestCase):
    def test_cyrillic_to_latin(self):
        self.assertEqual(to_latin("Музлатгич"), "Muzlatgich")
        self.assertEqual(to_latin("ўзбек"), "o'zbek")


class PublicApiLanguageTests(APITestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Muzlatgichlar", name_ru="Холодильники", slug="muz", order=1)
        brand = Brand.objects.create(name="Artel", slug="artel")
        self.product = Product.objects.create(
            name="Artel HD 455 muzlatgichi", name_ru="Холодильник Artel HD 455", slug="artel-hd",
            category=self.cat, brand=brand, price=100, stock=5,
            description="Artel muzlatgichi rasmiy kafolat bilan.", description_ru="С официальной гарантией.",
        )
        ProductSpec.objects.create(product=self.product, name="Rangi", value="Oq", name_ru="Цвет", value_ru="Белый")
        ProductSpec.objects.create(product=self.product, name="Sinf", value="A+", order=1)
        Banner.objects.create(title="Yangi chegirmalar", title_ru="Новые скидки", order=1)

    def get(self, url, lang):
        return self.client.get(url, HTTP_ACCEPT_LANGUAGE=lang).json()

    def test_uzbek_and_russian(self):
        uz, ru = (self.get("/api/products/artel-hd/", lang) for lang in ("uz", "ru"))
        self.assertEqual(uz["name"], "Artel HD 455 muzlatgichi")
        self.assertEqual(ru["name"], "Холодильник Artel HD 455")
        self.assertEqual(uz["specs"][0], {"name": "Rangi", "value": "Oq"})
        self.assertEqual(ru["specs"][0], {"name": "Цвет", "value": "Белый"})
        self.assertEqual(ru["category"]["name"], "Холодильники")
        self.assertEqual(ru["description"], "С официальной гарантией.")
        self.assertEqual(self.get("/api/banners/", "ru")[0]["title"], "Новые скидки")

    def test_russian_falls_back_to_uzbek(self):
        ru = self.get("/api/products/artel-hd/", "ru")
        self.assertEqual(ru["specs"][1], {"name": "Sinf", "value": "A+"})  # ruschasi kiritilmagan

    def test_unknown_language_is_uzbek(self):
        self.assertEqual(self.get("/api/products/artel-hd/", "uz-cyrl")["name"], "Artel HD 455 muzlatgichi")
        self.assertEqual(self.get("/api/products/artel-hd/", "en")["name"], "Artel HD 455 muzlatgichi")

    def test_search_in_latin_cyrillic_and_russian(self):
        for q in ("muzlatgich", "музлатгич", "холодильник"):
            r = self.client.get("/api/products/", {"search": q}).json()
            self.assertEqual(r["count"], 1, q)


class SimilarProductsTests(APITestCase):
    def test_same_category_first_then_parent(self):
        parent = Category.objects.create(name="Gadjetlar", slug="g")
        phones = Category.objects.create(name="Telefonlar", slug="tel", parent=parent)
        watches = Category.objects.create(name="Soatlar", slug="soat", parent=parent)
        tv = Category.objects.create(name="TV", slug="tv")
        sam, apple = Brand.objects.create(name="Samsung", slug="s"), Brand.objects.create(name="Apple", slug="a")

        def make(slug, cat, brand, price, **kw):
            return Product.objects.create(name=slug, slug=slug, category=cat, brand=brand, price=price,
                                          stock=kw.pop("stock", 5), **kw)

        current = make("s25", phones, sam, 1000)
        make("iphone", phones, apple, 1100)
        make("a56", phones, sam, 500)
        make("old", phones, sam, 1000, stock=0)          # tugagan — ko'rsatilmaydi
        make("hidden", phones, sam, 1000, is_active=False)
        make("watch", watches, sam, 300)
        make("tv", tv, sam, 1000)                         # boshqa bo'lim — ko'rsatilmaydi

        names = [p["name"] for p in self.client.get("/api/products/s25/similar/").json()]
        # Avval shu kategoriya (shu brend oldin), keyin ota kategoriya
        self.assertEqual(names, ["a56", "iphone", "watch"])
        self.assertNotIn(current.slug, names)


class SeoTests(APITestCase):
    def test_robots_and_sitemap(self):
        from django.utils import timezone
        cat = Category.objects.create(name="Noutbuklar", slug="noutbuklar")
        gone = Category.objects.create(name="Eski", slug="eski", deleted_at=timezone.now())
        Product.objects.create(name="A", slug="bor-mahsulot", category=cat, price=1, stock=1)
        Product.objects.create(name="B", slug="nofaol", category=cat, price=1, is_active=False)
        Product.objects.create(name="C", slug="ochirilgan", category=cat, price=1, deleted_at=timezone.now())
        Product.objects.create(name="D", slug="ochirilgan-kat", category=gone, price=1)

        r = self.client.get("/robots.txt")
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn("Sitemap: http://testserver/sitemap.xml", body)
        self.assertIn("Disallow: /seller/", body)
        self.assertNotIn("Disallow: /api", body)  # Google sahifani chizishda API dan ma'lumot oladi

        r = self.client.get("/sitemap.xml")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/xml; charset=utf-8")
        xml = r.content.decode()
        self.assertIn("<loc>http://testserver/catalog/noutbuklar</loc>", xml)
        self.assertIn("<loc>http://testserver/product/bor-mahsulot</loc>", xml)
        for hidden in ("nofaol", "ochirilgan", "ochirilgan-kat", "catalog/eski"):
            self.assertNotIn(hidden + "<", xml)


class PrerenderTests(APITestCase):
    """Mahsulot/katalog sahifalari serverdan tayyor title, description, schema va matn bilan keladi."""
    INDEX = ('<!doctype html><html lang="uz"><head><meta charset="UTF-8" />\n'
             '<title>Rendershop — elektronika</title>\n'
             '<meta name="description" content="standart" />\n'
             '<meta property="og:title" content="standart" />\n'
             '<script type="module" src="/assets/app-abc.js"></script>\n'
             '</head><body><div id="root"></div></body></html>')

    def setUp(self):
        import os, tempfile
        fd, self.index_path = tempfile.mkstemp(suffix=".html")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(self.INDEX)
        os.environ["SHOP_INDEX_FILE"] = self.index_path
        os.environ.pop("SHOP_INDEX_URL", None)
        self.cat = Category.objects.create(name="Sichqonchalar", name_ru="Мыши", slug="sichqonchalar")
        brand = Brand.objects.create(name="Logitech", slug="logitech")
        self.p = Product.objects.create(name='Sichqoncha "M185" <simsiz>', slug="m185", category=self.cat,
                                        brand=brand, price=49000, old_price=59000, stock=3, sku="M185")
        ProductSpec.objects.create(product=self.p, name="Ulanish", value="USB radio")

    def tearDown(self):
        import os
        os.environ.pop("SHOP_INDEX_FILE", None)
        os.remove(self.index_path)

    def test_product_page(self):
        import json, re
        r = self.client.get("/product/m185")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertEqual(html.count("<title>"), 1)
        self.assertIn("<title>Sichqoncha &quot;M185&quot; &lt;simsiz&gt;: narxi va xususiyatlari — Rendershop</title>",
                      html)
        self.assertNotIn('content="standart"', html)
        self.assertIn('<link rel="canonical" href="http://testserver/product/m185" />', html)
        self.assertIn('<script type="module" src="/assets/app-abc.js">', html)  # React baribir yuklanadi
        self.assertIn("49 000 so'm", html)
        self.assertIn("<th>Ulanish</th><td>USB radio</td>", html)
        self.assertIn('<a href="/catalog/sichqonchalar">Sichqonchalar</a>', html)
        ld = json.loads(re.search(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S).group(1))
        product, crumbs = ld["@graph"]
        self.assertEqual(product["offers"]["price"], "49000")
        self.assertEqual(product["offers"]["priceCurrency"], "UZS")
        self.assertEqual(product["offers"]["availability"], "https://schema.org/InStock")
        self.assertEqual(product["brand"]["name"], "Logitech")
        self.assertEqual([i["name"] for i in crumbs["itemListElement"]][-2:], ["Sichqonchalar", self.p.name])

    def test_category_page_and_filters(self):
        html = self.client.get("/catalog/sichqonchalar").content.decode()
        self.assertIn("<title>Sichqonchalar — narxlari, Toshkentda sotib olish — Rendershop</title>", html)
        self.assertIn('<a href="/product/m185">', html)
        self.assertIn("1 ta mahsulot, narxlar 49 000 so&#x27;mdan", html)
        self.assertIn('content="index, follow"', html)
        html = self.client.get("/catalog/sichqonchalar?search=x").content.decode()
        self.assertIn('content="noindex, follow"', html)
        html = self.client.get("/catalog").content.decode()
        self.assertIn('<a href="/catalog/sichqonchalar">', html)

    def test_hidden_and_missing_are_404(self):
        self.p.is_active = False
        self.p.save()
        for url in ("/product/m185", "/product/yoq", "/catalog/yoq"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 404, url)
            self.assertIn('<div id="root">', r.content.decode())  # React "topilmadi" deb chizadi

    def test_no_index_html_gives_503(self):
        import os
        os.environ["SHOP_INDEX_FILE"] = self.index_path + ".yoq"
        self.assertEqual(self.client.get("/product/m185").status_code, 503)  # nginx oddiy index.html beradi

    def test_google_merchant_feed(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        Product.objects.create(name="Rasmsiz", slug="rasmsiz", category=self.cat, price=1, stock=1)
        tasviriy = Product.objects.create(name="Tasviriy", slug="tasviriy", category=self.cat, price=1, stock=1,
                                          image=SimpleUploadedFile("namuna-t.jpg", b"x", content_type="image/jpeg"))
        self.p.image = SimpleUploadedFile("m.jpg", b"x", content_type="image/jpeg")
        self.p.save()
        try:
            r = self.client.get("/google-merchant.xml")
            self.assertEqual(r.status_code, 200)
            xml = r.content.decode()
            self.assertIn("<g:link>http://testserver/product/m185</g:link>", xml)
            self.assertIn("<g:price>59000 UZS</g:price><g:sale_price>49000 UZS</g:sale_price>", xml)
            self.assertIn("<g:availability>in_stock</g:availability>", xml)
            self.assertIn("<g:brand>Logitech</g:brand>", xml)
            self.assertIn("<g:image_link>http://testserver/media/products/", xml)
            self.assertNotIn("rasmsiz", xml)
            self.assertNotIn("tasviriy", xml)  # tasviriy rasm Google'ga mahsulot surati sifatida berilmaydi
            r = self.client.get("/product/tasviriy")
            self.assertIn('"image": []', r.content.decode())
        finally:
            self.p.image.delete(save=False)
            tasviriy.image.delete(save=False)


class ProductRatingTests(APITestCase):
    def test_default_and_average(self):
        from django.contrib.auth.models import User
        from comments.models import Comment
        cat = Category.objects.create(name="C", slug="c")
        rated = Product.objects.create(name="A", slug="a", category=cat, price=1, stock=1)
        plain = Product.objects.create(name="B", slug="b", category=cat, price=1, stock=1)
        u = User.objects.create_user("u", password="x")
        top = Comment.objects.create(product=rated, user=u, text="a", rating=5)
        Comment.objects.create(product=rated, user=u, text="b", rating=4)
        Comment.objects.create(product=rated, user=u, text="yashirin", rating=1, is_hidden=True)
        Comment.objects.create(product=rated, user=u, text="javob", rating=1, parent=top)

        data = self.client.get("/api/products/").json()
        items = {p["slug"]: p for p in data["results"]}
        self.assertEqual((items["a"]["rating"], items["a"]["ratings_count"]), (4.5, 2))
        self.assertEqual((items["b"]["rating"], items["b"]["ratings_count"]), (5.0, 0))
        one = self.client.get("/api/products/a/").json()
        self.assertEqual((one["rating"], one["ratings_count"]), (4.5, 2))
        self.assertEqual(plain.comments.count(), 0)


class ProductViewsTests(APITestCase):
    def test_view_counter(self):
        cat = Category.objects.create(name="C", slug="c")
        p = Product.objects.create(name="A", slug="a", category=cat, price=1, stock=1)
        Product.objects.create(name="B", slug="yopiq", category=cat, price=1, is_active=False)
        before = Product.objects.get(pk=p.pk).updated_at

        self.client.get("/api/products/a/")  # oddiy o'qish sanalmaydi
        self.assertEqual(Product.objects.get(pk=p.pk).views, 0)
        r = self.client.post("/api/products/a/view/", HTTP_AUTHORIZATION="Bearer eskirgan")
        self.assertEqual((r.status_code, r.data["views"]), (200, 1))
        self.assertEqual(self.client.get("/api/products/").json()["results"][0]["views"] >= 0, True)
        self.assertEqual(Product.objects.get(pk=p.pk).updated_at, before)
        self.assertEqual(self.client.post("/api/products/yopiq/view/").status_code, 404)


class ThumbnailTests(APITestCase):
    """Kartochka uchun kichik WebP: ro'yxatda thumb manzili, birinchi so'rovda yasaladi, begona yo'llar yopiq."""

    def setUp(self):
        import io
        import tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image

        self.tmp = tempfile.TemporaryDirectory()
        self.settings_ctx = override_settings(MEDIA_ROOT=self.tmp.name)
        self.settings_ctx.enable()
        buf = io.BytesIO()
        Image.new("RGB", (1000, 1000), (200, 30, 30)).save(buf, "JPEG")
        cat = Category.objects.create(name="Monitor", slug="monitor")
        self.p = Product.objects.create(name="M", slug="m", category=cat, price=1, stock=1,
                                        image=SimpleUploadedFile("m.jpg", buf.getvalue(), content_type="image/jpeg"))

    def tearDown(self):
        self.settings_ctx.disable()
        self.tmp.cleanup()

    def test_thumb_generated_once_and_small(self):
        import io

        from PIL import Image

        thumb = self.client.get("/api/products/").json()["results"][0]["thumb"]
        self.assertRegex(thumb, r"^http://testserver/media/thumbs/400/products/m[^/]*\.jpg\.\d+\.webp$")
        path = thumb.removeprefix("http://testserver")
        r = self.client.get(path)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/webp")
        im = Image.open(io.BytesIO(b"".join(r.streaming_content)))
        r.close()
        self.assertEqual(im.size, (400, 400))
        again = self.client.get(path)  # ikkinchi marta — diskdagisi
        self.assertEqual(again.status_code, 200)
        again.close()

    def test_bad_paths_rejected(self):
        from .thumbs import thumb_url

        name = self.p.image.name
        for path in (f"/media/thumbs/400/{name}.1.webp",               # mtime mos emas
                     f"/media/thumbs/999/{name}.1.webp",               # ruxsat yo'q kenglik
                     "/media/thumbs/400/products/../../etc/passwd.1.webp",
                     thumb_url(self.p.image).replace("products/", "products/./"),  # kanonik bo'lmagan nom
                     thumb_url(self.p.image).replace(".jpg.", ".jpg.000"),          # mtime oldida nollar
                     "/media/thumbs/400/brands/x.png.1.webp"):         # mahsulot rasmi emas
            self.assertEqual(self.client.get(path).status_code, 404, path)
