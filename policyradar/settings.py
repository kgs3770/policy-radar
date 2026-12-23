"""Django settings for the PolicyRadar project.

PolicyRadar re-uses the real Korean National Assembly bill dataset collected in
the `kgs3770/laws-radar` repository.  The SQLite database and the analytics JSON
artifacts are produced by:

    python scripts/ingest_laws_radar.py --source ../laws-radar-ref
    python scripts/build_analytics.py

See README.md for the one-command bootstrap.
"""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY", "django-insecure-policyradar-local-dev-key-change-me"
)
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "radar.apps.RadarConfig",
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

ROOT_URLCONF = "policyradar.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "radar" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "radar.context_processors.site_meta",
            ],
        },
    },
]

WSGI_APPLICATION = "policyradar.wsgi.application"

# ---------------------------------------------------------------------------
# Database (SQLite, built by scripts/ingest_laws_radar.py)
# ---------------------------------------------------------------------------
DATA_DIR = Path(os.environ.get("POLICYRADAR_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("POLICYRADAR_DB", str(DATA_DIR / "policyradar.sqlite3")),
        "OPTIONS": {"timeout": 30},
    }
}

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "radar" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Analytics artifacts produced by scripts/build_analytics.py
ANALYTICS_DIR = Path(os.environ.get("POLICYRADAR_ANALYTICS_DIR", DATA_DIR / "analytics"))
REPORT_PATH = Path(
    os.environ.get("POLICYRADAR_REPORT", BASE_DIR / "reports" / "policy_trend_report.md")
)

# Snapshot metadata (latest roll-call vote date in the reused dataset)
DATA_SNAPSHOT_DATE = "2025-05-01"
ASSEMBLY_AGES = [20, 21, 22]
