"""Configuración única del proyecto Django (API REST + panel web).

Los templates y estáticos del panel viven en la carpeta hermana ../web.
"""
import os
import sys
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # .../backend
WEB_DIR = BASE_DIR.parent / "web"                  # .../web

load_dotenv(BASE_DIR / ".env")


def _env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "si", "sí"}


SECRET_KEY = os.getenv("SECRET_KEY", "solo-desarrollo-no-usar-en-produccion")
DEBUG = _env_bool("DEBUG", False)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
# Orígenes HTTPS desde los que se aceptan formularios del panel (p. ej. https://llavesatm.pythonanywhere.com).
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# --- Producción (DEBUG=False): HTTPS y cookies seguras -------------------------
if not DEBUG:
    if SECRET_KEY == "solo-desarrollo-no-usar-en-produccion" and not (len(sys.argv) > 1 and sys.argv[1] == "test"):
        raise RuntimeError("Falta SECRET_KEY en .env: no se puede iniciar en producción con la clave de desarrollo.")
    # PythonAnywhere termina el HTTPS en su proxy y lo informa con este encabezado.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "3600"))   # subir a 31536000 cuando todo esté estable
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    # Errores al registro de errores de PythonAnywhere (pestaña Web → Error log).
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {"consola": {"class": "logging.StreamHandler"}},
        "loggers": {"django": {"handlers": ["consola"], "level": "WARNING"}},
    }
# La sesión del panel vence tras 10 horas sin uso (una jornada).
SESSION_COOKIE_AGE = int(os.getenv("SESSION_COOKIE_AGE", str(10 * 3600)))

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "core",
    "api",
    "panel",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [WEB_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "panel.context_processors.usuario_actual",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Base de datos -----------------------------------------------------------


DATABASE_URL = os.getenv("DATABASE_URL")
# `manage.py test` usa SQLite por defecto y NUNCA toca Supabase, salvo que se pida
# explícitamente con PRUEBAS_EN_SUPABASE=1 (Django crearía la base test_postgres).
EJECUTANDO_PRUEBAS = len(sys.argv) > 1 and sys.argv[1] == "test"
if EJECUTANDO_PRUEBAS and not _env_bool("PRUEBAS_EN_SUPABASE", False):
    DATABASE_URL = None
if DATABASE_URL:
    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, ssl_require=True)}
else:
    # Sin DATABASE_URL: SQLite local, útil solo para pruebas/desarrollo sin Supabase.
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "dev.sqlite3"}}

# Esquema PostgreSQL para las tablas internas de Django (ver core/apps.py).
DB_SCHEMA_DJANGO = os.getenv("DB_SCHEMA_DJANGO", "django")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Las pruebas crean las tablas de negocio a partir de los modelos (managed=False).
TEST_RUNNER = "config.test_runner.UnmanagedTablesTestRunner"

# --- Autenticación -----------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
]
LOGIN_URL = "panel:login"
LOGIN_REDIRECT_URL = "panel:dashboard"
LOGOUT_REDIRECT_URL = "panel:login"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "api.exceptions.manejador_excepciones",
}

# --- Internacionalización ----------------------------------------------------
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"  # GMT-3 en horario de verano, GMT-4 en invierno.
USE_I18N = True
USE_TZ = True

# --- Estáticos (viven en ../web/static) --------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [WEB_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Reglas de negocio configurables (única fuente de estos valores) ---------
GEOCERCA_RADIO_METROS = float(os.getenv("GEOCERCA_RADIO_METROS", "100"))
GEOCERCA_PRECISION_MAX_METROS = float(os.getenv("GEOCERCA_PRECISION_MAX_METROS", "50"))
TRASPASO_TTL_SEGUNDOS = int(os.getenv("TRASPASO_TTL_SEGUNDOS", "120"))

# Máximo de llaveros que un vigilante puede retirar en un mismo turno (valor inicial; el administrador lo cambia en el panel).
MAX_RETIROS_POR_TURNO = int(os.getenv("MAX_RETIROS_POR_TURNO", "10"))
# Una jornada de tesorero abierta por más de estas horas se considera terminada (olvidó cerrarla).
JORNADA_MAX_HORAS = int(os.getenv("JORNADA_MAX_HORAS", "16"))

# Orden de traspaso del tesorero: plazo para ejecutarla (valor inicial; el administrador lo cambia en el panel).
ORDEN_TRASPASO_VIGENCIA_MINUTOS = int(os.getenv("ORDEN_TRASPASO_VIGENCIA_MINUTOS", "120"))
# Sin orden del tesorero no hay traspaso. Solo las pruebas automáticas heredadas lo desactivan.
TRASPASO_REQUIERE_ORDEN = _env_bool("TRASPASO_REQUIERE_ORDEN", True)

# Huella GPS del traspaso.
# Código escrito o pegado (sin cámara): permitido con alerta durante la demo; en producción poner False.
TRASPASO_PERMITIR_CODIGO_MANUAL = os.getenv("TRASPASO_PERMITIR_CODIGO_MANUAL", "true").strip().lower() in ("1", "true", "si", "sí", "yes")
# Lectura GPS más antigua que esto se rechaza (evita reenviar una ubicación vieja).
GPS_ANTIGUEDAD_MAX_SEGUNDOS = int(os.getenv("GPS_ANTIGUEDAD_MAX_SEGUNDOS", "120"))

