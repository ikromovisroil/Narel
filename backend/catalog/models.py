from decimal import Decimal

from django.db import models
from django.utils import timezone


PLACEHOLDER_PREFIX = "namuna-"


def is_placeholder_image(name) -> bool:
    """Haqiqiy surat topilmagan mahsulotga qo'yilgan tasviriy rasm (brend + kategoriya belgisi).
    Saytda ko'rsatiladi, lekin Google'ga mahsulot surati sifatida berilmaydi."""
    return str(name or "").rsplit("/", 1)[-1].startswith(PLACEHOLDER_PREFIX)


class SoftDeleteQuerySet(models.QuerySet):
    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def deleted(self):
        return self.filter(deleted_at__isnull=False)


class SoftDeleteMixin:
    def soft_delete(self):
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at"])

    def restore(self):
        self.deleted_at = None
        self.save(update_fields=["deleted_at"])


class Category(SoftDeleteMixin, models.Model):
    name = models.CharField("Nomi", max_length=120)
    name_ru = models.CharField("Nomi (ruscha)", max_length=120, blank=True)
    slug = models.SlugField(unique=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )
    icon = models.ImageField("Ikonka", upload_to="categories/", blank=True)
    order = models.PositiveIntegerField("Tartib", default=0)
    # O'chirilgan (yashirilgan): saytda va admin panelda ko'rinmaydi, Django admin'da qoladi va qaytarsa bo'ladi.
    # Buyurtmalar, izohlar va tarix saqlanib qoladi.
    deleted_at = models.DateTimeField("O'chirilgan vaqti", null=True, blank=True, db_index=True)

    objects = SoftDeleteQuerySet.as_manager()

    class Meta:
        verbose_name = "Kategoriya"
        verbose_name_plural = "Kategoriyalar"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Brand(SoftDeleteMixin, models.Model):
    name = models.CharField("Nomi", max_length=100)
    slug = models.SlugField(unique=True)
    logo = models.ImageField("Logo", upload_to="brands/", blank=True)
    # O'chirilgan (yashirilgan): saytda va admin panelda ko'rinmaydi, Django admin'da qoladi va qaytarsa bo'ladi.
    # Buyurtmalar, izohlar va tarix saqlanib qoladi.
    deleted_at = models.DateTimeField("O'chirilgan vaqti", null=True, blank=True, db_index=True)

    objects = SoftDeleteQuerySet.as_manager()

    class Meta:
        verbose_name = "Brend"
        verbose_name_plural = "Brendlar"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(SoftDeleteMixin, models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products", verbose_name="Kategoriya"
    )
    brand = models.ForeignKey(
        Brand, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="products", verbose_name="Brend",
    )
    name = models.CharField("Nomi", max_length=200)
    name_ru = models.CharField("Nomi (ruscha)", max_length=200, blank=True)
    slug = models.SlugField(unique=True, max_length=220)
    sku = models.CharField("Mahsulot kodi", max_length=50, blank=True)
    description = models.TextField("Tavsif", blank=True)
    description_ru = models.TextField("Tavsif (ruscha)", blank=True)
    price = models.DecimalField("Narxi", max_digits=14, decimal_places=0)
    old_price = models.DecimalField(
        "Eski narxi", max_digits=14, decimal_places=0, null=True, blank=True
    )
    stock = models.PositiveIntegerField("Ombordagi soni", default=0)
    image = models.ImageField("Asosiy rasm", upload_to="products/", blank=True)
    is_active = models.BooleanField("Faol", default=True)
    is_hit = models.BooleanField("Xit savdo", default=False)
    is_new = models.BooleanField("Yangi", default=False)
    views = models.PositiveIntegerField("Ko'rishlar soni", default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # O'chirilgan (yashirilgan): saytda va admin panelda ko'rinmaydi, Django admin'da qoladi va qaytarsa bo'ladi.
    # Buyurtmalar, izohlar va tarix saqlanib qoladi.
    deleted_at = models.DateTimeField("O'chirilgan vaqti", null=True, blank=True, db_index=True)

    objects = SoftDeleteQuerySet.as_manager()

    INSTALLMENT_MONTHS = 12

    class Meta:
        verbose_name = "Mahsulot"
        verbose_name_plural = "Mahsulotlar"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def discount_percent(self) -> int:
        if self.old_price and self.old_price > self.price:
            return int((self.old_price - self.price) * 100 / self.old_price)
        return 0

    @property
    def monthly_price(self) -> int:
        """12 oylik muddatli to'lovda oylik summa (ustamasiz, taxminiy)."""
        return int((self.price / Decimal(self.INSTALLMENT_MONTHS)).quantize(Decimal("1")))


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("Rasm", upload_to="products/")
    order = models.PositiveIntegerField("Tartib", default=0)

    class Meta:
        verbose_name = "Mahsulot rasmi"
        verbose_name_plural = "Mahsulot rasmlari"
        ordering = ["order"]


class ProductSpec(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="specs")
    name = models.CharField("Xususiyat", max_length=120)
    value = models.CharField("Qiymati", max_length=255)
    name_ru = models.CharField("Xususiyat (ruscha)", max_length=120, blank=True)
    value_ru = models.CharField("Qiymati (ruscha)", max_length=255, blank=True)
    order = models.PositiveIntegerField("Tartib", default=0)

    class Meta:
        verbose_name = "Xususiyat"
        verbose_name_plural = "Xususiyatlar"
        ordering = ["order"]


class Banner(models.Model):
    title = models.CharField("Sarlavha", max_length=200)
    title_ru = models.CharField("Sarlavha (ruscha)", max_length=200, blank=True)
    subtitle = models.CharField("Qo'shimcha matn", max_length=255, blank=True)
    subtitle_ru = models.CharField("Qo'shimcha matn (ruscha)", max_length=255, blank=True)
    image = models.ImageField("Rasm", upload_to="banners/", blank=True)
    link = models.CharField("Havola", max_length=255, blank=True)
    order = models.PositiveIntegerField("Tartib", default=0)
    is_active = models.BooleanField("Faol", default=True)

    class Meta:
        verbose_name = "Banner"
        verbose_name_plural = "Bannerlar"
        ordering = ["order"]

    def __str__(self):
        return self.title
