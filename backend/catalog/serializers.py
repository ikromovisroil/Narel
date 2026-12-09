from django.db.models import Avg, Count
from rest_framework import serializers

from comments.models import Comment

from .i18n import get_lang, localized
from .models import Banner, Brand, Category, Product, ProductImage, ProductSpec
from .thumbs import thumb_url


class LangMixin:
    """So'rov tilini (uz / ru) aniqlaydi."""

    @property
    def lang(self):
        if not hasattr(self, "_lang"):
            self._lang = get_lang(self.context.get("request"))
        return self._lang


class CategorySerializer(LangMixin, serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    children = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "icon", "parent", "children"]

    def get_name(self, obj):
        return localized(obj, "name", self.lang)

    def get_children(self, obj):
        # prefetch'da faqat o'chirilmaganlar; boshqa joyda chaqirilsa ham o'chirilganlar chiqmasin
        children = [c for c in obj.children.all() if c.deleted_at is None]
        return CategorySerializer(children, many=True, context=self.context).data


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug", "logo"]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image"]


class ProductSpecSerializer(LangMixin, serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    value = serializers.SerializerMethodField()

    class Meta:
        model = ProductSpec
        fields = ["name", "value"]

    def get_name(self, obj):
        return localized(obj, "name", self.lang)

    def get_value(self, obj):
        return localized(obj, "value", self.lang)


DEFAULT_RATING = 5.0  # hali baholanmagan mahsulot uchun


def ratings_for(product_ids):
    """{mahsulot_id: (o'rtacha baho, baholar soni)}. Izohlar sahifasidagi xulosa bilan bir xil qoida:
    faqat ko'rinadigan asosiy izohlar."""
    rows = (Comment.objects.filter(product_id__in=product_ids, parent__isnull=True, is_hidden=False,
                                   rating__isnull=False)
            .order_by().values("product_id").annotate(avg=Avg("rating"), n=Count("id")))
    return {r["product_id"]: (round(r["avg"], 1), r["n"]) for r in rows}


class ProductListSerializer(LangMixin, serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    rating = serializers.SerializerMethodField()
    ratings_count = serializers.SerializerMethodField()
    brand = BrandSerializer(read_only=True)
    category = serializers.SlugRelatedField(slug_field="slug", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "slug", "price", "old_price", "discount_percent",
            "monthly_price", "stock", "image", "brand", "category", "is_hit", "is_new", "rating", "ratings_count",
            "views", "thumb",
        ]

    thumb = serializers.SerializerMethodField()

    def get_thumb(self, obj) -> str | None:
        """Kartochka uchun 400 px WebP (asl rasm 1000 px JPEG)."""
        url = thumb_url(obj.image)
        request = self.context.get("request")
        return request.build_absolute_uri(url) if url and request else url

    def get_name(self, obj):
        return localized(obj, "name", self.lang)

    def _rating(self, obj):
        # Ro'yxatda baholar bitta so'rov bilan olinadi (har mahsulotga alohida so'rov ketmasin)
        root = self.parent
        if isinstance(root, serializers.ListSerializer) and root.instance is not None:
            if not hasattr(root, "_ratings"):
                root._ratings = ratings_for([p.pk for p in root.instance])
            ratings = root._ratings
        else:
            ratings = ratings_for([obj.pk])
        return ratings.get(obj.pk, (DEFAULT_RATING, 0))

    def get_rating(self, obj) -> float:
        return self._rating(obj)[0]

    def get_ratings_count(self, obj) -> int:
        return self._rating(obj)[1]


class ProductDetailSerializer(ProductListSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    specs = ProductSpecSerializer(many=True, read_only=True)
    category = CategorySerializer(read_only=True)
    description = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ["sku", "description", "images", "specs"]

    def get_description(self, obj):
        return localized(obj, "description", self.lang)


class BannerSerializer(LangMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    subtitle = serializers.SerializerMethodField()

    class Meta:
        model = Banner
        fields = ["id", "title", "subtitle", "image", "link"]

    def get_title(self, obj):
        return localized(obj, "title", self.lang)

    def get_subtitle(self, obj):
        return localized(obj, "subtitle", self.lang)
