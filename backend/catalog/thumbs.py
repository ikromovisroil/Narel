"""Mahsulot kartalari uchun kichik WebP rasmlar.

Kartochka ~250 px, asl rasm esa 1000 px JPEG — telefonda katalog sekin ochiladi. Shuning uchun ro'yxatlarda
`thumb` beriladi: /media/thumbs/<kenglik>/<asl yo'l>.<mtime>.webp

Birinchi so'rovda nginx faylni topmaydi va Django'ga uzatadi; Django uni yasab media/thumbs/ ga yozadi,
keyingi so'rovlarni nginx diskdan o'zi beradi. Nomdagi mtime asl rasm almashtirilsa eskisini ishlatmaslik uchun.
"""
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from django.views.decorators.http import require_GET
from PIL import Image

WIDTHS = {400}
DEFAULT_WIDTH = 400
SOURCE_DIRS = ("products/",)  # faqat mahsulot rasmlari — boshqa fayllardan nusxa yasalmaydi
QUALITY = 80
Image.MAX_IMAGE_PIXELS = 40_000_000  # juda katta (zararli) rasm xotirani to'ldirmasin


def _mtime(name):
    try:
        return int(os.stat(Path(settings.MEDIA_ROOT) / name).st_mtime)
    except OSError:
        return None


def thumb_url(field, width=DEFAULT_WIDTH):
    """Ro'yxat uchun kichik rasm manzili (nisbiy, /media/... bilan). Rasm bo'lmasa None."""
    if not field or not str(field.name).startswith(SOURCE_DIRS):
        return None
    mtime = _mtime(field.name)
    if mtime is None:
        return None
    return f"/{settings.MEDIA_URL.strip('/')}/thumbs/{width}/{field.name}.{mtime}.webp"


@require_GET
def thumb_view(request, width, path):
    """GET /media/thumbs/<width>/<path>.<mtime>.webp — yasaydi, saqlaydi va qaytaradi."""
    if width not in WIDTHS or not path.endswith(".webp"):
        raise Http404
    stem, _, rest = path[: -len(".webp")].rpartition(".")
    if not stem or not rest.isdigit() or not stem.startswith(SOURCE_DIRS):
        raise Http404
    media = Path(settings.MEDIA_ROOT).resolve()
    src = (media / stem).resolve()
    if media not in src.parents or not src.is_file():
        raise Http404  # ../ bilan media'dan tashqariga chiqib bo'lmaydi
    rel = src.relative_to(media).as_posix()
    # Faqat bitta (kanonik) nom: "products//a.jpg", "products/./a.jpg" kabi variantlar bilan
    # bitta rasmdan ko'p nusxa yasab diskni to'ldirib bo'lmasin
    if not rel.startswith(SOURCE_DIRS) or path != f"{rel}.{rest}.webp":
        raise Http404
    if int(src.stat().st_mtime) != int(rest):
        raise Http404  # eski yoki o'ylab topilgan nom — cheksiz fayl yasalmasin

    dest = media / "thumbs" / str(width) / f"{rel}.{rest}.webp"
    if not dest.exists():
        try:
            with Image.open(src) as im:
                im.load()
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                im.thumbnail((width, width), Image.Resampling.LANCZOS)
                dest.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".tmp")
                with os.fdopen(fd, "wb") as f:
                    im.save(f, "WEBP", quality=QUALITY, method=4)
                os.chmod(tmp, 0o644)  # mkstemp 0600 yaratadi — nginx o'qiy olmay 403 berardi
                os.replace(tmp, dest)  # bir vaqtda ikki so'rov kelsa ham yarim fayl ko'rinmaydi
        except (OSError, Image.DecompressionBombError) as exc:
            raise Http404 from exc
    response = FileResponse(open(dest, "rb"), content_type="image/webp")
    response["Cache-Control"] = "public, max-age=2592000"
    return response
