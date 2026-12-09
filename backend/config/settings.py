import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def env_bool(name, default):
    value = os.getenv(name)
    return default if value is None or value.strip() == "" else value.strip().lower() in ("1", "true", "yes", "on")


DEBUG = os.getenv("DEBUG", "False") == "True"
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY and DEBUG:
    SECRET_KEY = "dev-insecure-key-faqat-lokal-uchun"
# Serverda kuchsiz yoki yo'q kalit bilan ishga tushmasin (u tokenlar va SMS kod xeshlarini himoya qiladi)
if not DEBUG and (len(SECRET_KEY) < 40 or "insecure" in SECRET_KEY):
    raise ImproperlyConfigured(
        "SECRET_KEY kamida 40 belgili tasodifiy qiymat bo'lishi kerak. Yaratish: "
        "python -c \"from django.core.management.utils import get_random_secret_key as g; print(g())\""
    )
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

# ---------- Server xavfsizligi ----------
# Server proksi (nginx) ortida bo'lsa 1. Shunda mijozning haqiqiy IP manzili X-Forwarded-For dan olinadi.
# 0 — sarlavha e'tiborga olinmaydi (soxtalashtirib limitlarni aylanib o'tib bo'lmaydi).
NUM_PROXIES = int(os.getenv("NUM_PROXIES", "0") or 0)
# HTTPS: serverda (DEBUG=False) sukut bo'yicha yoqiq
HTTPS = env_bool("HTTPS", not DEBUG)
if HTTPS:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000") or 0)
    if NUM_PROXIES:
        # nginx HTTPS'ni o'zi qabul qiladi va Django'ga "X-Forwarded-Proto: https" yuboradi
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")
# Harakatlar jurnali necha kun saqlanadi (python manage.py prune_audit)
AUDIT_KEEP_DAYS = int(os.getenv("AUDIT_KEEP_DAYS", "365") or 365)
# Django admin manzili (standart "admin/" o'rniga boshqasini qo'yish tavsiya etiladi)
DJANGO_ADMIN_URL = (os.getenv("DJANGO_ADMIN_URL", "admin").strip().strip("/") or "admin") + "/"

INSTALLED_APPS = [
    "jazzmin",  # Django admin ko'rinishi (config/jazzmin.py) — django.contrib.admin dan oldin
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "catalog",
    "orders",
    "dashboard",
    "payments",
    "staff",
    "comments",
    "audit",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "audit.middleware.AuditMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "shop"),
        "USER": os.getenv("POSTGRES_USER", "shop"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "shop"),
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uz"
# Django/DRF xabarlari tili (Accept-Language bo'yicha)
LANGUAGES = [("uz", "O'zbekcha"), ("ru", "Русский")]
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "config" / "static"]  # Rendershop logosi (Django admin): static/rendershop/

from .jazzmin import JAZZMIN_SETTINGS, JAZZMIN_UI_TWEAKS  # noqa: E402,F401
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 12,
    # Izoh yozish: bir foydalanuvchi daqiqasiga 10 tagacha
    "DEFAULT_THROTTLE_RATES": {"comments": "10/min", "password": "10/min", "otp": "5/min", "otp_verify": "10/min",
                                "product_view": "60/min", "orders": "10/hour"},
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Limitlar uchun IP: proksi soni (yuqoridagi NUM_PROXIES)
    "NUM_PROXIES": NUM_PROXIES,
}

# Swagger (/api/docs/). DEBUG'da hamma uchun ochiq, serverda — faqat /admin/ ga kirgan xodim
SPECTACULAR_SETTINGS = {
    "TITLE": "Rendershop API",
    "DESCRIPTION": (
        "Rendershop internet-do'koni API'si. To'liq izohlar: docs/API.md. "
        "Token olish: mijoz — /api/auth/code/send/ + /api/auth/code/verify/, xodim — /api/auth/login/. "
        "Keyin yuqoridagi **Authorize** tugmasiga `access` tokenni kiriting."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # CDN versiyalari qotirilgan (redoc@latest ESM'ga o'tgan va sahifa bo'sh chiqadi)
    "SWAGGER_UI_DIST": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.20.0",
    "SWAGGER_UI_FAVICON_HREF": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.20.0/favicon-32x32.png",
    "REDOC_DIST": "https://cdn.jsdelivr.net/npm/redoc@2.5.0",
    "PREPROCESSING_HOOKS": ["config.schema.only_v1"],
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "config.schema.tag_by_path",
    ],
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v1/",
    "SWAGGER_UI_SETTINGS": {"persistAuthorization": True, "displayRequestDuration": True, "filter": True},
    "TAGS": [
        {"name": "auth", "description": "Kirish, tokenlar, profil"},
        {"name": "catalog", "description": "Kategoriya, brend, banner, mahsulotlar"},
        {"name": "orders", "description": "Mijoz buyurtmalari (berilgan mahsulotlar savatdan avtomatik chiqadi)"},
        {"name": "account", "description": "Sevimlilar va savat — serverda, sayt va ilovada bir xil"},
        {"name": "comments", "description": "Mahsulot izohlari"},
        {"name": "store", "description": "Do'kon ma'lumotlari, to'lov usullari, oferta"},
        {"name": "admin", "description": "Admin panel API (xodimlar, bo'lim ruxsatlari bilan)"},
    ],
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=1),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    # Xodimlar jadvalidagi "Oxirgi kirish" ustuni uchun
    "UPDATE_LAST_LOGIN": True,
    # Har yangilashda yangi refresh token; eskisi va chiqishdagisi bekor qilinadi (o'g'irlangan token ishlamaydi)
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# Kesh: limitlar, SMS token va kirish bloklari barcha worker'lar uchun umumiy bo'lishi kerak.
# REDIS_URL bo'lsa Redis (pip install redis), aks holda ma'lumotlar bazasi (jadval migratsiyada yaratiladi).
if os.getenv("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.getenv("REDIS_URL")}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "narel_cache"}}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

# Kirish: login, email yoki telefon raqami bilan
AUTHENTICATION_BACKENDS = ["orders.auth.LoginEmailPhoneBackend"]

# Google orqali kirish: Google Cloud Console -> OAuth Client ID (Web). Bo'sh bo'lsa tugma ko'rinmaydi.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()


# SMS (Eskiz.uz). Bo'sh bo'lsa va DEBUG=True — test rejimi: kod konsolga chiqadi.
ESKIZ_EMAIL = os.getenv("ESKIZ_EMAIL", "").strip()
ESKIZ_PASSWORD = os.getenv("ESKIZ_PASSWORD", "").strip()
ESKIZ_FROM = os.getenv("ESKIZ_FROM", "4546").strip()
# Balans shu qiymatdan kam bo'lsa admin panel bosh sahifasida ogohlantirish chiqadi
ESKIZ_LOW_BALANCE = int(os.getenv("ESKIZ_LOW_BALANCE", "20000") or 0)
# Android Chrome kodni o'zi to'ldirishi uchun sayt domeni (masalan rendershop.uz). Bo'sh — o'chiq.
# Diqqat: domen qo'shilsa SMS matni o'zgaradi — Eskiz kabinetida yangi matnni ham moderatsiyadan o'tkazing.
SMS_OTP_DOMAIN = os.getenv("SMS_OTP_DOMAIN", "").strip().removeprefix("https://").removeprefix("http://").strip("/")
