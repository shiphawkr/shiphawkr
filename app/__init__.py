"""
ShipHawk Application Factory
=============================
Creates and configures the Flask application using Flask AppBuilder.
"""

import os
import logging
import click

from flask import Flask
from flask_appbuilder import AppBuilder, SQLA
from flask_mail import Mail
from dotenv import load_dotenv

load_dotenv()

# ── Extensions (module-level, not yet bound to app) ───────────────────────────
db = SQLA()
mail = Mail()
appbuilder = None  # set in create_app


def create_app(config_name: str = None):
    """
    Flask application factory.

    Usage:
        app = create_app()            # reads FLASK_ENV from .env
        app = create_app("testing")   # explicit config
    """
    global appbuilder

    app = Flask(__name__, template_folder="templates")

    # ── Load config ────────────────────────────────────────────────────────
    from config import config_by_name

    env = config_name or os.environ.get("FLASK_ENV", "development")
    app.config.from_object(config_by_name.get(env, config_by_name["development"]))

    # ── Logging ────────────────────────────────────────────────────────────
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # ── Init extensions ────────────────────────────────────────────────────
    db.init_app(app)
    mail.init_app(app)

    # Import all models so SQLAlchemy metadata is populated before create_all
    from app import models  # noqa: F401

    with app.app_context():
        # Create all tables so FAB security manager can initialise them
        db.create_all()

        # Initialise AppBuilder inside the context so db.session is valid
        appbuilder = AppBuilder(app, db.session)

        # Register views and APIs (URL routes)
        _register_views(app, appbuilder)
        _register_apis(appbuilder)

    # ── Multi-tenant middleware ────────────────────────────────────────────
    from app.middleware import detect_tenant, SubdomainRewriteMiddleware
    app.before_request(detect_tenant)

    # Wrap the WSGI app so subdomain requests are rewritten BEFORE Flask
    # route matching.  abc.shiphawkr.com/wallet/ → /abc/wallet/ internally.
    base_domain = app.config.get("BASE_DOMAIN", "shiphawkr.com")
    app.wsgi_app = SubdomainRewriteMiddleware(app.wsgi_app, base_domain)

    # ── Guard against stale FAB session user IDs (after DB rebuild) ───────
    @app.before_request
    def guard_stale_fab_session():
        """
        FAB's load_user crashes with AttributeError when a session cookie
        holds a user_id that no longer exists in the DB.
        Clear the flask-login session key so it returns AnonymousUser instead.
        """
        from flask import session
        uid = session.get("_user_id") or session.get("user_id")
        if uid:
            try:
                from flask_appbuilder.security.sqla.models import User
                exists = db.session.get(User, int(uid))
                if exists is None:
                    session.clear()
            except Exception:
                session.clear()

    # ── Tenant portal Blueprint: /<slug>/ routes ──────────────────────────
    from app.views import tenant_portal
    app.register_blueprint(tenant_portal)

    # ── Template context: inject tenant into every template ───────────────
    @app.context_processor
    def inject_tenant():
        from flask import g
        tenant = getattr(g, "tenant", None)
        tenant_subdomain = getattr(g, "tenant_subdomain", None)
        tenant_prefix = getattr(g, "tenant_prefix", "")
        return dict(
            current_tenant=tenant,
            tenant_subdomain=tenant_subdomain,
            tenant_prefix=tenant_prefix,
        )

    @app.context_processor
    def inject_wallet_balance():
        """Inject wallet balance into all tenant portal templates."""
        from flask import g
        from app.models import Wallet
        tenant = getattr(g, "tenant", None)
        if tenant:
            try:
                wallet = db.session.query(Wallet).filter_by(tenant_id=tenant.id).first()
                return dict(wallet_balance=wallet.balance_tokens if wallet else 0)
            except Exception:
                pass
        return dict(wallet_balance=None)

    # ── Register CLI commands ──────────────────────────────────────────────
    @app.cli.command("create-db")
    def create_db_command():
        """Create all database tables (first-time setup)."""
        with app.app_context():
            db.create_all()
            click.echo("✓ Database tables created.")

    # ── Start background scheduler (skip in testing) ───────────────────────
    if not app.config.get("TESTING"):
        from app.tasks import start_scheduler
        start_scheduler(app)

    return app


def _register_views(app, ab):
    from app.views import (
        CarrierModelView,
        ShipmentModelView,
        TrackingCheckpointModelView,
        AlertModelView,
        DashboardView,
        PublicTrackingView,
        TenantModelView,
        RechargeOfferModelView,
    )

    # Shipments group
    ab.add_view(ShipmentModelView,           "Shipments",        icon="fa-truck",         category="Shipments", category_icon="fa-truck")
    ab.add_view(TrackingCheckpointModelView, "Tracking History", icon="fa-map-marker",    category="Shipments")
    ab.add_view(AlertModelView,              "Alerts",           icon="fa-bell",          category="Shipments")

    # Settings group
    ab.add_view(CarrierModelView,        "Carriers",         icon="fa-building", category="Settings", category_icon="fa-cog")
    ab.add_view(TenantModelView,         "Tenants",          icon="fa-sitemap",  category="Settings")
    ab.add_view(RechargeOfferModelView,  "Recharge Offers",  icon="fa-gift",     category="Settings")

    # Top-level
    ab.add_view(DashboardView, "Dashboard", icon="fa-tachometer", category="")

    # Public (no menu)
    ab.add_view_no_menu(PublicTrackingView)


def _register_apis(ab):
    from app.api import (
        CarrierRestApi,
        ShipmentRestApi,
        TrackingCheckpointRestApi,
        AlertRestApi,
        PublicTrackingApi,
    )

    ab.add_api(CarrierRestApi)
    ab.add_api(ShipmentRestApi)
    ab.add_api(TrackingCheckpointRestApi)
    ab.add_api(AlertRestApi)
    ab.add_api(PublicTrackingApi)
