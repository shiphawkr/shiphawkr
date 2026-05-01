import os
from dotenv import load_dotenv

load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    # ── Security ──────────────────────────────────────────
    SECRET_KEY = os.environ.get("SECRET_KEY", "fallback-secret-key-change-me")
    WTF_CSRF_ENABLED = True

    # ── Database ──────────────────────────────────────────
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(basedir, 'shiphawk.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ── FAB ───────────────────────────────────────────────
    FAB_API_SWAGGER_UI = True
    FAB_ADD_SECURITY_VIEWS = True
    FAB_ROLES_MAPPING = {}

    # ── Mail ──────────────────────────────────────────────
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "localhost")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "True") == "True"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "ShipHawk <noreply@shiphawk.local>")

    # ── Teams ─────────────────────────────────────────────
    TEAMS_WEBHOOK_URL = os.environ.get("TEAMS_WEBHOOK_URL", "")

    # ── Multi-tenancy ─────────────────────────────────────
    # Production:  abc.shiphawkr.com  → Tenant(subdomain='abc')
    # Local dev:   ?tenant=abc        → same, via query param fallback
    BASE_DOMAIN = os.environ.get("BASE_DOMAIN", "shiphawkr.com")

    # ── Tracking ──────────────────────────────────────────
    TRACKING_POLL_INTERVAL_MINUTES = int(
        os.environ.get("TRACKING_POLL_INTERVAL_MINUTES", 15)
    )
    TRACKING_PROVIDER = os.environ.get("TRACKING_PROVIDER", "dummy")

    # ── Carrier Keys ──────────────────────────────────────
    DELHIVERY_API_KEY = os.environ.get("DELHIVERY_API_KEY", "")
    BLUEDART_API_KEY = os.environ.get("BLUEDART_API_KEY", "")
    DTDC_API_KEY = os.environ.get("DTDC_API_KEY", "")

    # ── Razorpay Payment Gateway ───────────────────────────
    # Get test keys from https://dashboard.razorpay.com/
    RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_REPLACE_ME")
    RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "REPLACE_ME_SECRET")


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    WTF_CSRF_ENABLED = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    MAIL_SUPPRESS_SEND = True


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
