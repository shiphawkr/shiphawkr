"""
Flask AppBuilder Views
======================
ModelView classes for the admin UI — each maps to a database model.
Multi-tenant: views scoped by URL path prefix.

URL structure:
  /                   → master (ShipHawkr admin) — sees all data
  /abc/               → ABC Logistics tenant portal
  /xyz/shipments/     → XYZ Commerce shipments list
  (any new tenant registered in DB is automatically accessible at /<slug>/)
"""

from flask import redirect, url_for, flash, g, request, Blueprint, render_template, abort, session
from functools import wraps
from flask_appbuilder import ModelView, BaseView, expose
from flask_appbuilder.models.sqla.interface import SQLAInterface
from flask_appbuilder.models.sqla.filters import FilterEqual
from flask_appbuilder.actions import action
from flask_appbuilder.security.decorators import has_access

from app.models import (
    Tenant,
    TenantUser,
    TenantRole,
    TenantCarrierConfig,
    TenantChannelIntegration,
    Carrier,
    Shipment,
    TrackingCheckpoint,
    Alert,
    ShipmentStatus,
    Wallet,
    WalletTransaction,
    WalletTransactionType,
    RechargeOffer,
    WalletRecharge,
    PaymentStatus,
    TenantNotificationConfig,
)


# ── Tenant-aware base mixin ───────────────────────────────────────────────────

class TenantFilterMixin:
    """
    Apply to any ModelView whose model has a `tenant_id` column.

    Behaviour:
      - Master account (g.tenant is None)  → no filter, sees ALL records.
      - Tenant subdomain (g.tenant set)    → restricts queries to that tenant only.

    Also auto-assigns tenant_id on add/edit so tenant users cannot create
    records belonging to a different tenant.
    """

    @property
    def base_filters(self):
        """Dynamically applied to every list/show/edit/delete query."""
        if getattr(g, "tenant", None) is not None:
            return [["tenant_id", FilterEqual, g.tenant.id]]
        return []

    @base_filters.setter
    def base_filters(self, value):
        # FAB calls self.base_filters = [] during __init__ — we intentionally
        # ignore the write so our property getter always returns the live value.
        pass

    def pre_add(self, item):
        if getattr(g, "tenant", None) is not None:
            item.tenant_id = g.tenant.id

    def pre_update(self, item):
        if getattr(g, "tenant", None) is not None:
            item.tenant_id = g.tenant.id


# ── Tenant Management View (master admin only) ────────────────────────────────

class TenantModelView(ModelView):
    """CRUD for tenants — accessible only from the master account."""
    datamodel = SQLAInterface(Tenant)
    route_base = "/tenant"

    list_title = "Tenants (B2B Clients)"
    show_title = "Tenant Detail"
    add_title  = "Add Tenant / Store"
    edit_title = "Edit Tenant"

    list_columns  = ["name", "subdomain", "plan", "contact_email", "is_active", "created_at"]
    show_columns  = ["name", "subdomain", "logo_url", "contact_email", "plan", "is_active", "created_at"]
    add_columns   = ["name", "subdomain", "logo_url", "contact_email", "plan", "is_active"]
    edit_columns  = add_columns
    search_columns = ["name", "subdomain"]
    label_columns = {
        "name":          "Store / Company Name",
        "subdomain":     "Subdomain (e.g. 'abc' → abc.shiphawkr.com)",
        "logo_url":      "Logo URL",
        "contact_email": "Admin Email",
        "plan":          "Plan",
        "is_active":     "Active",
        "created_at":    "Created",
    }
    base_order = ("created_at", "desc")


# ── Recharge Offer View (master admin) ────────────────────────────────────────

class RechargeOfferModelView(ModelView):
    """Master admin: create and manage token recharge plans for tenant users."""
    datamodel = SQLAInterface(RechargeOffer)
    route_base = "/recharge-offer"

    list_title = "Recharge Offers"
    add_title  = "Add Recharge Offer"
    edit_title = "Edit Recharge Offer"

    list_columns  = ["name", "price_inr", "tokens", "description", "is_active", "sort_order"]
    add_columns   = ["name", "price_inr", "tokens", "description", "is_active", "sort_order"]
    edit_columns  = add_columns
    show_columns  = ["name", "price_inr", "tokens", "description", "is_active", "sort_order", "created_at"]
    search_columns = ["name"]
    label_columns = {
        "name":        "Offer Name",
        "price_inr":   "Price (₹ INR)",
        "tokens":      "Tokens Credited",
        "description": "Description",
        "is_active":   "Active",
        "sort_order":  "Display Order",
        "created_at":  "Created",
    }
    base_order = ("sort_order", "asc")


# ── Carrier View ──────────────────────────────────────────────────────────────

class CarrierModelView(ModelView):
    """Carriers are global (shared across all tenants, no tenant_id filter)."""
    datamodel = SQLAInterface(Carrier)
    route_base = "/carrier"

    list_columns  = ["name", "code", "is_active", "created_at"]
    show_columns  = ["name", "code", "tracking_url_template", "api_endpoint", "is_active", "created_at"]
    add_columns   = ["name", "code", "tracking_url_template", "api_endpoint", "is_active"]
    edit_columns  = add_columns
    search_columns = ["name", "code"]
    label_columns = {
        "name": "Carrier Name", "code": "Carrier Code",
        "tracking_url_template": "Tracking URL Template",
        "api_endpoint": "API Endpoint", "is_active": "Active", "created_at": "Created",
    }


# ── Checkpoint inline view ────────────────────────────────────────────────────

class TrackingCheckpointInlineView(ModelView):
    datamodel = SQLAInterface(TrackingCheckpoint)
    list_columns = ["event_time", "status_code", "location", "description", "is_notified"]
    add_columns  = ["event_time", "status_code", "location", "description"]
    edit_columns = add_columns


# ── Shipment View ─────────────────────────────────────────────────────────────

class ShipmentModelView(TenantFilterMixin, ModelView):
    datamodel = SQLAInterface(Shipment)
    route_base = "/shipment"

    list_columns = [
        "awb_number", "carrier", "reference_number", "status",
        "consignee_name", "origin_city", "destination_city", "estimated_delivery", "last_synced_at",
    ]
    show_columns = [
        "awb_number", "carrier", "reference_number", "status",
        "consignee_name", "consignee_phone", "consignee_email",
        "origin_city", "destination_city", "destination_pincode", "destination_address",
        "estimated_delivery", "actual_delivery",
        "weight_kg", "dimensions_cm", "last_synced_at",
        "created_at", "updated_at",
        "checkpoints",
    ]
    add_columns = [
        "awb_number", "carrier", "reference_number", "status",
        "consignee_name", "consignee_phone", "consignee_email",
        "origin_city", "destination_city", "destination_pincode", "destination_address",
        "estimated_delivery", "weight_kg", "dimensions_cm",
    ]
    edit_columns = add_columns
    search_columns = ["awb_number", "reference_number", "consignee_name", "status"]
    label_columns = {
        "awb_number": "AWB Number", "carrier": "Carrier",
        "reference_number": "Reference / Order #",
        "status": "Status",
        "consignee_name": "Consignee Name", "consignee_phone": "Consignee Phone",
        "consignee_email": "Consignee Email",
        "origin_city": "Origin", "destination_city": "Destination",
        "destination_pincode": "Pincode", "destination_address": "Address",
        "estimated_delivery": "EDD", "actual_delivery": "Delivered On",
        "weight_kg": "Weight (kg)", "dimensions_cm": "Dimensions (cm)",
        "last_synced_at": "Last Synced", "created_at": "Created", "updated_at": "Updated",
    }
    base_order = ("created_at", "desc")
    related_views = [TrackingCheckpointInlineView]

    @action("sync_tracking", "Sync Tracking", "Fetch latest tracking for selected shipments?", "fa-refresh")
    def sync_tracking(self, items):
        from app.tracking_engine import sync_shipment_tracking
        total = 0
        for shipment in items:
            total += sync_shipment_tracking(shipment)
        flash(f"Synced {len(items)} shipment(s). {total} new event(s) fetched.", "success")
        return redirect(self.get_redirect())


# ── Alert View ────────────────────────────────────────────────────────────────

class AlertModelView(ModelView):
    datamodel = SQLAInterface(Alert)
    route_base = "/alert"

    list_columns = ["shipment", "alert_type", "status", "recipient", "sent_at", "created_at"]
    show_columns = ["shipment", "alert_type", "status", "recipient", "subject", "body", "error_message", "sent_at"]
    add_columns  = ["shipment", "alert_type", "recipient", "subject", "body"]
    edit_columns = add_columns
    search_columns = ["recipient", "status"]
    label_columns = {
        "shipment": "Shipment", "alert_type": "Type", "status": "Status",
        "recipient": "Recipient", "subject": "Subject", "body": "Body",
        "error_message": "Error", "sent_at": "Sent At", "created_at": "Created",
    }
    base_order = ("created_at", "desc")


# ── Tracking Checkpoint View ──────────────────────────────────────────────────

class TrackingCheckpointModelView(ModelView):
    datamodel = SQLAInterface(TrackingCheckpoint)
    route_base = "/checkpoint"

    list_columns  = ["shipment", "event_time", "status_code", "location", "description", "is_notified"]
    show_columns  = list_columns + ["created_at"]
    add_columns   = ["shipment", "event_time", "status_code", "location", "description"]
    edit_columns  = add_columns
    search_columns = ["status_code", "location", "description"]
    base_order = ("event_time", "desc")


# ── Dashboard View ────────────────────────────────────────────────────────────

class DashboardView(BaseView):
    route_base   = "/dashboard"
    default_view = "index"

    @expose("/")
    @has_access
    def index(self):
        from app import db
        from app.models import Shipment, ShipmentStatus
        from sqlalchemy import func

        tenant = getattr(g, "tenant", None)

        def _q(model):
            q = db.session.query(model)
            if tenant and hasattr(model, "tenant_id"):
                q = q.filter(model.tenant_id == tenant.id)
            return q

        total_shipments = _q(Shipment).count()
        delivered  = _q(Shipment).filter(Shipment.status == ShipmentStatus.DELIVERED).count()
        in_transit = _q(Shipment).filter(Shipment.status == ShipmentStatus.IN_TRANSIT).count()
        exceptions = _q(Shipment).filter(Shipment.status == ShipmentStatus.EXCEPTION).count()

        recent_shipments = (
            _q(Shipment).order_by(Shipment.created_at.desc()).limit(10).all()
        )

        status_q = _q(Shipment).with_entities(Shipment.status, func.count(Shipment.id)).group_by(Shipment.status).all()
        chart_labels = [s.value for s, _ in status_q]
        chart_data   = [c for _, c in status_q]

        return self.render_template(
            "dashboard.html",
            total_shipments=total_shipments,
            delivered=delivered,
            in_transit=in_transit,
            exceptions=exceptions,
            recent_shipments=recent_shipments,
            chart_labels=chart_labels,
            chart_data=chart_data,
        )


# ── Public Tracking View ──────────────────────────────────────────────────────

class PublicTrackingView(BaseView):
    route_base   = "/track"
    default_view = "index"

    @expose("/")
    @expose("/<string:awb>")
    def index(self, awb=None):
        from app import db
        from app.models import Shipment

        # Support both path param (/track/AWB123) and query param (?awb=AWB123)
        awb = awb or request.args.get("awb")
        tenant = getattr(g, "tenant", None)

        shipment = None
        if awb:
            q = db.session.query(Shipment).filter(Shipment.awb_number == awb)
            # On a tenant subdomain, only reveal shipments belonging to that tenant
            if tenant:
                q = q.filter(Shipment.tenant_id == tenant.id)
            shipment = q.first()

        return self.render_template("tracking.html", shipment=shipment, awb=awb)


# ══════════════════════════════════════════════════════════════════════════════
# TENANT PORTAL — Flask Blueprint at /<slug>/
# ══════════════════════════════════════════════════════════════════════════════
#
# Each registered tenant automatically gets a branded portal at /<slug>/.
# No code changes needed when new tenants sign up — the DB lookup handles it.
#
# Routes:
#   GET /<slug>/                → Tenant dashboard (stats + recent shipments)
#   GET /<slug>/login/          → Login page
#   POST /<slug>/login/         → Authenticate
#   POST /<slug>/logout/        → Logout
#   GET /<slug>/track/          → Tracking search form
#   GET /<slug>/track/<awb>     → Tracking result for a specific AWB
#   GET /<slug>/shipments/      → Tenant's shipment list
#   GET /<slug>/customers/      → Tenant's customer list
#   GET /<slug>/orders/         → Tenant's order list
#   GET/POST /<slug>/users/     → Team user management (admin only)
#   GET/POST /<slug>/users/new/ → Create a new team user
#   GET/POST /<slug>/users/<id>/edit/   → Edit team user
#   POST    /<slug>/users/<id>/delete/  → Delete team user
#   GET/POST /<slug>/roles/     → Role list (admin only)
#   GET/POST /<slug>/roles/new/ → Create role
#   GET/POST /<slug>/roles/<id>/edit/   → Edit role
#   POST    /<slug>/roles/<id>/delete/  → Delete role
# ══════════════════════════════════════════════════════════════════════════════

tenant_portal = Blueprint("tenant_portal", __name__)


# ── Notification helpers ──────────────────────────────────────────────────────

def _send_whatsapp_notification(notif_cfg, phone_to, shipment):
    """Send a WhatsApp Business API message about a shipment event."""
    if not notif_cfg or not notif_cfg.wa_enabled or not notif_cfg.wa_api_token:
        return False
    if not phone_to:
        return False
    try:
        import requests as _req
        phone_clean = "".join(c for c in phone_to if c.isdigit())
        url = (
            notif_cfg.wa_api_url
            or f"https://graph.facebook.com/v18.0/{notif_cfg.wa_phone_from}/messages"
        )
        status_text = shipment.status.value.replace("_", " ").title()
        message_body = (
            f"*ShipHawkr Update*\n"
            f"AWB: {shipment.awb_number}\n"
            f"Status: {status_text}\n"
            f"Carrier: {shipment.carrier.name if shipment.carrier else 'N/A'}\n"
            f"To: {shipment.destination_city or 'N/A'}"
        )
        payload = {
            "messaging_product": "whatsapp",
            "to": phone_clean,
            "type": "text",
            "text": {"body": message_body},
        }
        headers = {
            "Authorization": f"Bearer {notif_cfg.wa_api_token}",
            "Content-Type": "application/json",
        }
        resp = _req.post(url, json=payload, headers=headers, timeout=10)
        return resp.status_code in (200, 201)
    except Exception:
        return False


def _send_email_notification(notif_cfg, email_to, shipment):
    """Send an email notification about a shipment event via tenant SMTP."""
    if not notif_cfg or not notif_cfg.email_enabled or not notif_cfg.smtp_host:
        return False
    if not email_to:
        return False
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart

        status_text = shipment.status.value.replace("_", " ").title()
        subject = f"Shipment {shipment.awb_number} — {status_text}"
        from_addr = notif_cfg.email_from_address or notif_cfg.smtp_username or ""
        from_label = notif_cfg.email_from_name or "ShipHawkr"

        html_body = f"""
        <div style="font-family:sans-serif;max-width:480px;margin:0 auto;padding:24px;border:1px solid #e0e0e0;border-radius:8px;">
          <h2 style="color:#1a73e8;margin-top:0;">Shipment Update</h2>
          <table style="border-collapse:collapse;width:100%;">
            <tr><td style="padding:6px 0;color:#555;width:130px;"><b>AWB Number</b></td><td>{shipment.awb_number}</td></tr>
            <tr><td style="padding:6px 0;color:#555;"><b>Status</b></td>
                <td><span style="background:#e8f0fe;color:#1a73e8;padding:2px 10px;border-radius:12px;font-weight:600;">{status_text}</span></td></tr>
            <tr><td style="padding:6px 0;color:#555;"><b>Carrier</b></td><td>{shipment.carrier.name if shipment.carrier else 'N/A'}</td></tr>
            <tr><td style="padding:6px 0;color:#555;"><b>From</b></td><td>{shipment.origin_city or 'N/A'}</td></tr>
            <tr><td style="padding:6px 0;color:#555;"><b>To</b></td><td>{shipment.destination_city or 'N/A'}</td></tr>
            <tr><td style="padding:6px 0;color:#555;"><b>Consignee</b></td><td>{shipment.consignee_name or 'N/A'}</td></tr>
          </table>
          <p style="color:#888;font-size:0.82rem;margin-top:16px;">This is an automated notification from ShipHawkr.</p>
        </div>
        """

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{from_label} <{from_addr}>"
        msg["To"] = email_to
        msg.attach(MIMEText(html_body, "html"))

        port = notif_cfg.smtp_port or 587
        with smtplib.SMTP(notif_cfg.smtp_host, port, timeout=10) as server:
            if notif_cfg.smtp_use_tls:
                server.starttls()
            if notif_cfg.smtp_username and notif_cfg.smtp_password:
                server.login(notif_cfg.smtp_username, notif_cfg.smtp_password)
            server.sendmail(from_addr, email_to, msg.as_string())
        return True
    except Exception:
        return False


def _should_notify(notif_cfg, status):
    """Check if notifications are enabled for a given shipment status."""
    if not notif_cfg:
        return False
    status_map = {
        ShipmentStatus.BOOKED:            notif_cfg.notify_booked,
        ShipmentStatus.PICKED_UP:         notif_cfg.notify_picked_up,
        ShipmentStatus.IN_TRANSIT:        notif_cfg.notify_in_transit,
        ShipmentStatus.OUT_FOR_DELIVERY:  notif_cfg.notify_out_for_delivery,
        ShipmentStatus.DELIVERED:         notif_cfg.notify_delivered,
        ShipmentStatus.EXCEPTION:         notif_cfg.notify_exception,
    }
    return status_map.get(status, False)


def _fire_notifications(tenant, shipment):
    """Send WA + email notifications for a shipment event if configured."""
    from app import db
    notif_cfg = db.session.query(TenantNotificationConfig).filter_by(
        tenant_id=tenant.id).first()
    if not notif_cfg:
        return
    if not _should_notify(notif_cfg, shipment.status):
        return
    # WhatsApp to consignee phone
    if shipment.consignee_phone:
        _send_whatsapp_notification(notif_cfg, shipment.consignee_phone, shipment)
    # Email to consignee email
    if shipment.consignee_email:
        _send_email_notification(notif_cfg, shipment.consignee_email, shipment)


# ── Helpers ──────────────────────────────────────────────────────────────────

def _get_tenant_or_404(slug):
    """Lookup tenant by subdomain slug; 404 if not found or inactive."""
    from app.models import Tenant
    from app import db
    tenant = db.session.query(Tenant).filter_by(subdomain=slug, is_active=True).first()
    if not tenant:
        abort(404)
    return tenant


def _session_key(slug):
    return f"tenant_{slug}_user_id"


def _current_tenant_user(slug):
    """Return the logged-in TenantUser for this slug, or None."""
    from app import db
    uid = session.get(_session_key(slug))
    if not uid:
        return None
    user = db.session.get(TenantUser, uid)
    if not user or not user.is_active or user.tenant.subdomain != slug:
        session.pop(_session_key(slug), None)
        return None
    return user


# ── Auth decorators ───────────────────────────────────────────────────────────

def tenant_login_required(f):
    """Redirect to tenant login if the user is not authenticated."""
    @wraps(f)
    def decorated(slug, *args, **kwargs):
        user = _current_tenant_user(slug)
        if not user:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("tenant_portal.portal_login", slug=slug,
                                    next=request.path))
        g.tenant_user = user
        return f(slug, *args, **kwargs)
    return decorated


def tenant_admin_required(f):
    """Require tenant admin (is_admin=True or role with can_manage_users)."""
    @wraps(f)
    def decorated(slug, *args, **kwargs):
        user = _current_tenant_user(slug)
        if not user:
            flash("Please log in.", "warning")
            return redirect(url_for("tenant_portal.portal_login", slug=slug))
        if not user.can_manage_users:
            flash("You don't have permission to access this page.", "danger")
            return redirect(url_for("tenant_portal.portal_dashboard", slug=slug))
        g.tenant_user = user
        return f(slug, *args, **kwargs)
    return decorated


# ── Login / Logout ────────────────────────────────────────────────────────────

@tenant_portal.route("/<slug>/login/", methods=["GET", "POST"])
def portal_login(slug):
    tenant = _get_tenant_or_404(slug)
    # Already logged in? redirect to dashboard
    if _current_tenant_user(slug):
        return redirect(url_for("tenant_portal.portal_dashboard", slug=slug))

    error = None
    if request.method == "POST":
        from app import db
        from datetime import datetime
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = (
            db.session.query(TenantUser)
            .filter_by(tenant_id=tenant.id, email=email, is_active=True)
            .first()
        )
        if user and user.check_password(password):
            session[_session_key(slug)] = user.id
            user.last_login = datetime.utcnow()
            db.session.commit()
            next_url = request.args.get("next") or url_for("tenant_portal.portal_dashboard", slug=slug)
            return redirect(next_url)
        error = "Invalid email or password."

    return render_template("tenant_login.html", tenant=tenant, slug=slug, error=error)


@tenant_portal.route("/<slug>/logout/", methods=["POST"])
def portal_logout(slug):
    session.pop(_session_key(slug), None)
    flash("You have been logged out.", "info")
    return redirect(url_for("tenant_portal.portal_login", slug=slug))


@tenant_portal.route("/<slug>/")
@tenant_login_required
def portal_dashboard(slug):
    """Tenant-branded dashboard: stats + recent shipments."""
    from app import db
    from app.models import Shipment, ShipmentStatus
    from sqlalchemy import func

    tenant = _get_tenant_or_404(slug)

    total_shipments = db.session.query(Shipment).filter(Shipment.tenant_id == tenant.id).count()
    delivered  = db.session.query(Shipment).filter(
        Shipment.tenant_id == tenant.id, Shipment.status == ShipmentStatus.DELIVERED).count()
    in_transit = db.session.query(Shipment).filter(
        Shipment.tenant_id == tenant.id, Shipment.status == ShipmentStatus.IN_TRANSIT).count()
    exceptions = db.session.query(Shipment).filter(
        Shipment.tenant_id == tenant.id, Shipment.status == ShipmentStatus.EXCEPTION).count()

    recent_shipments = (
        db.session.query(Shipment)
        .filter(Shipment.tenant_id == tenant.id)
        .order_by(Shipment.created_at.desc())
        .limit(10).all()
    )

    status_q = (
        db.session.query(Shipment.status, func.count(Shipment.id))
        .filter(Shipment.tenant_id == tenant.id)
        .group_by(Shipment.status).all()
    )
    chart_labels = [s.value for s, _ in status_q]
    chart_data   = [c for _, c in status_q]

    return render_template(
        "tenant_dashboard.html",
        tenant=tenant,
        slug=slug,
        total_shipments=total_shipments,
        delivered=delivered,
        in_transit=in_transit,
        exceptions=exceptions,
        recent_shipments=recent_shipments,
        chart_labels=chart_labels,
        chart_data=chart_data,
        tenant_user=g.tenant_user,
    )


@tenant_portal.route("/<slug>/track/")
@tenant_portal.route("/<slug>/track/<awb>")
@tenant_login_required
def portal_tracking(slug, awb=None):
    """Tenant-branded tracking page."""
    from app import db
    from app.models import Shipment

    tenant = _get_tenant_or_404(slug)
    awb = awb or request.args.get("awb")

    shipment = None
    if awb:
        shipment = (
            db.session.query(Shipment)
            .filter(Shipment.awb_number == awb, Shipment.tenant_id == tenant.id)
            .first()
        )

    return render_template(
        "tenant_tracking.html",
        tenant=tenant,
        slug=slug,
        shipment=shipment,
        awb=awb,
        current_tenant=tenant,
        tenant_user=g.tenant_user,
    )


@tenant_portal.route("/<slug>/shipments/")
@tenant_login_required
def portal_shipments(slug):
    """Tenant's shipment list with search/filter."""
    from app import db
    from app.models import Shipment, Carrier

    tenant = _get_tenant_or_404(slug)
    page   = request.args.get("page", 1, type=int)
    status_filter = request.args.get("status", "")
    search = request.args.get("q", "").strip()

    query = (
        db.session.query(Shipment)
        .filter(Shipment.tenant_id == tenant.id)
    )
    if status_filter:
        from app.models import ShipmentStatus as SS
        try:
            query = query.filter(Shipment.status == SS(status_filter))
        except ValueError:
            pass
    if search:
        like = f"%{search}%"
        query = query.filter(
            Shipment.awb_number.ilike(like) |
            Shipment.reference_number.ilike(like) |
            Shipment.consignee_name.ilike(like)
        )
    query = query.order_by(Shipment.created_at.desc())
    total = query.count()
    per_page = 20
    shipments = query.offset((page - 1) * per_page).limit(per_page).all()
    carriers = db.session.query(Carrier).filter_by(is_active=True).order_by(Carrier.name).all()

    return render_template(
        "tenant_shipments.html",
        tenant=tenant,
        slug=slug,
        shipments=shipments,
        carriers=carriers,
        page=page,
        total=total,
        per_page=per_page,
        pages=(total + per_page - 1) // per_page,
        tenant_user=g.tenant_user,
        status_filter=status_filter,
        search=search,
    )


@tenant_portal.route("/<slug>/shipments/new/", methods=["GET", "POST"])
@tenant_login_required
def portal_shipment_new(slug):
    """Create a single shipment."""
    from app import db
    from app.models import Shipment, Carrier, ShipmentStatus

    tenant = _get_tenant_or_404(slug)
    carriers = db.session.query(Carrier).filter_by(is_active=True).order_by(Carrier.name).all()
    errors = {}

    if request.method == "POST":
        awb = request.form.get("awb_number", "").strip()
        ref = request.form.get("reference_number", "").strip()
        carrier_id = request.form.get("carrier_id") or None
        status_val = request.form.get("status", ShipmentStatus.BOOKED.value)

        if not awb:
            errors["awb_number"] = "AWB number is required."
        elif db.session.query(Shipment).filter_by(awb_number=awb).first():
            errors["awb_number"] = "This AWB number already exists."

        # Check wallet balance before creating
        wallet = db.session.query(Wallet).filter_by(tenant_id=tenant.id).first()
        if not errors:
            if not wallet or wallet.balance_tokens < 1:
                errors["wallet"] = "Insufficient wallet tokens. Please recharge your wallet to create shipments."

        if not errors:
            from datetime import datetime as _dt
            edd_raw = request.form.get("estimated_delivery", "").strip()
            edd = None
            if edd_raw:
                try:
                    edd = _dt.strptime(edd_raw, "%Y-%m-%d")
                except ValueError:
                    pass
            s = Shipment(
                tenant_id=tenant.id,
                awb_number=awb,
                reference_number=ref or None,
                carrier_id=int(carrier_id) if carrier_id else None,
                status=ShipmentStatus(status_val),
                consignee_name=request.form.get("consignee_name", "").strip() or None,
                consignee_phone=request.form.get("consignee_phone", "").strip() or None,
                consignee_email=request.form.get("consignee_email", "").strip() or None,
                origin_city=request.form.get("origin_city", "").strip() or None,
                destination_city=request.form.get("destination_city", "").strip() or None,
                destination_pincode=request.form.get("destination_pincode", "").strip() or None,
                destination_address=request.form.get("destination_address", "").strip() or None,
                weight_kg=float(request.form.get("weight_kg") or 0) or None,
                dimensions_cm=request.form.get("dimensions_cm", "").strip() or None,
                estimated_delivery=edd,
            )
            db.session.add(s)
            db.session.flush()  # get s.id before committing

            # Deduct 1 token from wallet
            wallet.balance_tokens -= 1
            db.session.add(WalletTransaction(
                wallet_id=wallet.id,
                transaction_type=WalletTransactionType.DEBIT,
                tokens=1,
                description=f"Shipment created: {awb}",
                reference_id=awb,
            ))

            db.session.commit()
            # Fire notifications (non-blocking — failures silently ignored)
            try:
                _fire_notifications(tenant, s)
            except Exception:
                pass
            flash(f"Shipment {awb} created successfully. Wallet balance: {wallet.balance_tokens} tokens.", "success")
            return redirect(url_for("tenant_portal.portal_shipments", slug=slug))

    return render_template(
        "tenant_shipment_form.html",
        tenant=tenant, slug=slug,
        carriers=carriers, errors=errors, editing=None,
        tenant_user=g.tenant_user,
        wallet=db.session.query(Wallet).filter_by(tenant_id=tenant.id).first(),
    )


@tenant_portal.route("/<slug>/shipments/<int:shipment_id>/edit/", methods=["GET", "POST"])
@tenant_login_required
def portal_shipment_edit(slug, shipment_id):
    """Edit an existing shipment."""
    from app import db
    from app.models import Shipment, Carrier, ShipmentStatus

    tenant = _get_tenant_or_404(slug)
    shipment = db.session.get(Shipment, shipment_id)
    if not shipment or shipment.tenant_id != tenant.id:
        abort(404)
    carriers = db.session.query(Carrier).filter_by(is_active=True).order_by(Carrier.name).all()
    errors = {}

    if request.method == "POST":
        awb = request.form.get("awb_number", "").strip()
        if not awb:
            errors["awb_number"] = "AWB number is required."
        elif awb != shipment.awb_number:
            if db.session.query(Shipment).filter_by(awb_number=awb).first():
                errors["awb_number"] = "This AWB number already exists."

        if not errors:
            from datetime import datetime as _dt
            edd_raw = request.form.get("estimated_delivery", "").strip()
            shipment.awb_number = awb
            shipment.reference_number = request.form.get("reference_number", "").strip() or None
            carrier_id = request.form.get("carrier_id") or None
            shipment.carrier_id = int(carrier_id) if carrier_id else None
            shipment.status = ShipmentStatus(request.form.get("status", shipment.status.value))
            shipment.consignee_name = request.form.get("consignee_name", "").strip() or None
            shipment.consignee_phone = request.form.get("consignee_phone", "").strip() or None
            shipment.consignee_email = request.form.get("consignee_email", "").strip() or None
            shipment.origin_city = request.form.get("origin_city", "").strip() or None
            shipment.destination_city = request.form.get("destination_city", "").strip() or None
            shipment.destination_pincode = request.form.get("destination_pincode", "").strip() or None
            shipment.destination_address = request.form.get("destination_address", "").strip() or None
            shipment.weight_kg = float(request.form.get("weight_kg") or 0) or None
            shipment.dimensions_cm = request.form.get("dimensions_cm", "").strip() or None
            if edd_raw:
                try:
                    shipment.estimated_delivery = _dt.strptime(edd_raw, "%Y-%m-%d")
                except ValueError:
                    pass
            shipment.updated_at = _dt.utcnow()
            db.session.commit()
            try:
                _fire_notifications(tenant, shipment)
            except Exception:
                pass
            flash(f"Shipment {shipment.awb_number} updated.", "success")
            return redirect(url_for("tenant_portal.portal_shipments", slug=slug))

    return render_template(
        "tenant_shipment_form.html",
        tenant=tenant, slug=slug,
        carriers=carriers, errors=errors, editing=shipment,
        tenant_user=g.tenant_user,
    )


@tenant_portal.route("/<slug>/shipments/<int:shipment_id>/delete/", methods=["POST"])
@tenant_login_required
def portal_shipment_delete(slug, shipment_id):
    """Delete a shipment."""
    from app import db
    from app.models import Shipment

    tenant = _get_tenant_or_404(slug)
    shipment = db.session.get(Shipment, shipment_id)
    if not shipment or shipment.tenant_id != tenant.id:
        abort(404)
    awb = shipment.awb_number
    db.session.delete(shipment)
    db.session.commit()
    flash(f"Shipment {awb} deleted.", "success")
    return redirect(url_for("tenant_portal.portal_shipments", slug=slug))


@tenant_portal.route("/<slug>/shipments/import/", methods=["GET", "POST"])
@tenant_login_required
def portal_shipment_import(slug):
    """Bulk import shipments from a CSV file."""
    from app import db
    from app.models import Shipment, Carrier, ShipmentStatus
    import csv, io

    tenant = _get_tenant_or_404(slug)
    results = None

    if request.method == "POST":
        f = request.files.get("csv_file")
        if not f or not f.filename.endswith(".csv"):
            flash("Please upload a valid CSV file.", "danger")
            return redirect(url_for("tenant_portal.portal_shipment_import", slug=slug))

        content = f.read().decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(content))

        # Build carrier lookup by name/code
        carriers = {c.name.upper(): c for c in db.session.query(Carrier).all()}
        carriers.update({c.code.upper(): c for c in db.session.query(Carrier).all()})

        created, skipped, errors_list = 0, 0, []

        for row_num, row in enumerate(reader, start=2):
            awb = (row.get("awb_number") or row.get("AWB") or "").strip()
            if not awb:
                errors_list.append(f"Row {row_num}: missing AWB number — skipped.")
                skipped += 1
                continue

            if db.session.query(Shipment).filter_by(awb_number=awb).first():
                errors_list.append(f"Row {row_num}: AWB {awb} already exists — skipped.")
                skipped += 1
                continue

            # Carrier lookup
            carrier_raw = (row.get("carrier") or row.get("carrier_name") or "").strip().upper()
            carrier = carriers.get(carrier_raw)

            # Status
            status_raw = (row.get("status") or "booked").strip().lower()
            try:
                status = ShipmentStatus(status_raw)
            except ValueError:
                status = ShipmentStatus.BOOKED

            from datetime import datetime as _dt
            def parse_date(v):
                for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                    try:
                        return _dt.strptime(v.strip(), fmt)
                    except (ValueError, AttributeError):
                        pass
                return None

            s = Shipment(
                tenant_id=tenant.id,
                awb_number=awb,
                reference_number=(row.get("reference_number") or row.get("order_number") or "").strip() or None,
                carrier_id=carrier.id if carrier else None,
                status=status,
                consignee_name=(row.get("consignee_name") or "").strip() or None,
                consignee_phone=(row.get("consignee_phone") or "").strip() or None,
                consignee_email=(row.get("consignee_email") or "").strip() or None,
                origin_city=(row.get("origin_city") or "").strip() or None,
                destination_city=(row.get("destination_city") or "").strip() or None,
                destination_pincode=(row.get("destination_pincode") or row.get("pincode") or "").strip() or None,
                destination_address=(row.get("destination_address") or row.get("address") or "").strip() or None,
                weight_kg=float(row.get("weight_kg") or 0) or None,
                dimensions_cm=(row.get("dimensions_cm") or "").strip() or None,
                estimated_delivery=parse_date(row.get("estimated_delivery") or ""),
            )
            db.session.add(s)
            created += 1

        db.session.commit()
        results = {"created": created, "skipped": skipped, "errors": errors_list}
        if created:
            flash(f"Import complete: {created} shipment(s) created, {skipped} skipped.", "success")

    return render_template(
        "tenant_shipment_import.html",
        tenant=tenant, slug=slug,
        results=results,
        tenant_user=g.tenant_user,
    )


@tenant_portal.route("/<slug>/shipments/export/")
@tenant_login_required
def portal_shipment_export(slug):
    """Export all tenant shipments as a CSV download."""
    from app import db
    from app.models import Shipment
    import csv, io
    from flask import Response

    tenant = _get_tenant_or_404(slug)
    status_filter = request.args.get("status", "")
    search = request.args.get("q", "").strip()

    query = db.session.query(Shipment).filter(Shipment.tenant_id == tenant.id)
    if status_filter:
        from app.models import ShipmentStatus as SS
        try:
            query = query.filter(Shipment.status == SS(status_filter))
        except ValueError:
            pass
    if search:
        like = f"%{search}%"
        query = query.filter(
            Shipment.awb_number.ilike(like) |
            Shipment.reference_number.ilike(like) |
            Shipment.consignee_name.ilike(like)
        )
    shipments = query.order_by(Shipment.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "awb_number", "reference_number", "carrier",
        "status", "consignee_name", "consignee_phone", "consignee_email",
        "origin_city", "destination_city", "destination_pincode", "destination_address",
        "weight_kg", "dimensions_cm",
        "estimated_delivery", "actual_delivery",
        "created_at",
    ])
    for s in shipments:
        writer.writerow([
            s.awb_number,
            s.reference_number or "",
            s.carrier.name if s.carrier else "",
            s.status.value,
            s.consignee_name or "",
            s.consignee_phone or "",
            s.consignee_email or "",
            s.origin_city or "",
            s.destination_city or "",
            s.destination_pincode or "",
            s.destination_address or "",
            s.weight_kg or "",
            s.dimensions_cm or "",
            s.estimated_delivery.strftime("%Y-%m-%d") if s.estimated_delivery else "",
            s.actual_delivery.strftime("%Y-%m-%d") if s.actual_delivery else "",
            s.created_at.strftime("%Y-%m-%d %H:%M:%S") if s.created_at else "",
        ])

    output.seek(0)
    from datetime import date
    filename = f"shipments_{slug}_{date.today()}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── Team User Management (admin only) ────────────────────────────────────────

@tenant_portal.route("/<slug>/users/")
@tenant_admin_required
def portal_users(slug):
    """List all team users for this tenant."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    users = db.session.query(TenantUser).filter_by(tenant_id=tenant.id).order_by(TenantUser.name).all()
    return render_template("tenant_users.html", tenant=tenant, slug=slug,
                           users=users, tenant_user=g.tenant_user)


@tenant_portal.route("/<slug>/users/new/", methods=["GET", "POST"])
@tenant_admin_required
def portal_user_new(slug):
    """Create a new team user."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    roles = db.session.query(TenantRole).filter_by(tenant_id=tenant.id).all()
    errors = {}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        role_id = request.form.get("role_id") or None
        is_admin = request.form.get("is_admin") == "1"

        if not name:
            errors["name"] = "Name is required."
        if not email:
            errors["email"] = "Email is required."
        elif db.session.query(TenantUser).filter_by(tenant_id=tenant.id, email=email).first():
            errors["email"] = "This email is already registered for this store."
        if len(password) < 8:
            errors["password"] = "Password must be at least 8 characters."
        elif password != confirm:
            errors["confirm_password"] = "Passwords do not match."

        if not errors:
            user = TenantUser(
                tenant_id=tenant.id,
                email=email,
                name=name,
                role_id=int(role_id) if role_id else None,
                is_admin=is_admin,
                is_active=True,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash(f"User '{name}' created successfully.", "success")
            return redirect(url_for("tenant_portal.portal_users", slug=slug))

    return render_template("tenant_user_form.html", tenant=tenant, slug=slug,
                           roles=roles, errors=errors, editing=None,
                           tenant_user=g.tenant_user)


@tenant_portal.route("/<slug>/users/<int:user_id>/edit/", methods=["GET", "POST"])
@tenant_admin_required
def portal_user_edit(slug, user_id):
    """Edit a team user (role, active status, password reset)."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    user = db.session.get(TenantUser, user_id)
    if not user or user.tenant_id != tenant.id:
        abort(404)
    roles = db.session.query(TenantRole).filter_by(tenant_id=tenant.id).all()
    errors = {}

    if request.method == "POST":
        user.name = request.form.get("name", user.name).strip()
        email = request.form.get("email", "").strip().lower()
        role_id = request.form.get("role_id") or None
        user.is_admin = request.form.get("is_admin") == "1"
        user.is_active = request.form.get("is_active") == "1"
        new_pass = request.form.get("password", "").strip()
        confirm = request.form.get("confirm_password", "").strip()

        if email != user.email:
            dup = db.session.query(TenantUser).filter_by(
                tenant_id=tenant.id, email=email).first()
            if dup and dup.id != user_id:
                errors["email"] = "Another user already uses this email."
            else:
                user.email = email

        if new_pass:
            if len(new_pass) < 8:
                errors["password"] = "Password must be at least 8 characters."
            elif new_pass != confirm:
                errors["confirm_password"] = "Passwords do not match."
            else:
                user.set_password(new_pass)

        user.role_id = int(role_id) if role_id else None

        if not errors:
            db.session.commit()
            flash(f"User '{user.name}' updated.", "success")
            return redirect(url_for("tenant_portal.portal_users", slug=slug))

    return render_template("tenant_user_form.html", tenant=tenant, slug=slug,
                           roles=roles, errors=errors, editing=user,
                           tenant_user=g.tenant_user)


@tenant_portal.route("/<slug>/users/<int:user_id>/delete/", methods=["POST"])
@tenant_admin_required
def portal_user_delete(slug, user_id):
    """Delete a team user. Cannot delete yourself."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    user = db.session.get(TenantUser, user_id)
    if not user or user.tenant_id != tenant.id:
        abort(404)
    if user.id == g.tenant_user.id:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("tenant_portal.portal_users", slug=slug))
    db.session.delete(user)
    db.session.commit()
    flash(f"User '{user.name}' deleted.", "success")
    return redirect(url_for("tenant_portal.portal_users", slug=slug))


# ── Role Management (admin only) ─────────────────────────────────────────────

@tenant_portal.route("/<slug>/roles/")
@tenant_admin_required
def portal_roles(slug):
    """List all roles for this tenant."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    roles = db.session.query(TenantRole).filter_by(tenant_id=tenant.id).order_by(TenantRole.name).all()
    return render_template("tenant_roles.html", tenant=tenant, slug=slug,
                           roles=roles, tenant_user=g.tenant_user)


@tenant_portal.route("/<slug>/roles/new/", methods=["GET", "POST"])
@tenant_admin_required
def portal_role_new(slug):
    """Create a new role."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    errors = {}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            errors["name"] = "Role name is required."
        elif db.session.query(TenantRole).filter_by(tenant_id=tenant.id, name=name).first():
            errors["name"] = "A role with this name already exists."

        if not errors:
            role = TenantRole(
                tenant_id=tenant.id,
                name=name,
                can_view_shipments=request.form.get("can_view_shipments") == "1",
                can_track=request.form.get("can_track") == "1",
                can_manage_users=request.form.get("can_manage_users") == "1",
                can_manage_roles=request.form.get("can_manage_roles") == "1",
                can_manage_integrations=request.form.get("can_manage_integrations") == "1",
            )
            db.session.add(role)
            db.session.commit()
            flash(f"Role '{name}' created.", "success")
            return redirect(url_for("tenant_portal.portal_roles", slug=slug))

    return render_template("tenant_role_form.html", tenant=tenant, slug=slug,
                           errors=errors, editing=None, tenant_user=g.tenant_user)


@tenant_portal.route("/<slug>/roles/<int:role_id>/edit/", methods=["GET", "POST"])
@tenant_admin_required
def portal_role_edit(slug, role_id):
    """Edit a role."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    role = db.session.get(TenantRole, role_id)
    if not role or role.tenant_id != tenant.id:
        abort(404)
    errors = {}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            errors["name"] = "Role name is required."
        else:
            dup = db.session.query(TenantRole).filter_by(tenant_id=tenant.id, name=name).first()
            if dup and dup.id != role_id:
                errors["name"] = "Another role with this name already exists."

        if not errors:
            role.name = name
            role.can_view_shipments = request.form.get("can_view_shipments") == "1"
            role.can_track = request.form.get("can_track") == "1"
            role.can_manage_users = request.form.get("can_manage_users") == "1"
            role.can_manage_roles = request.form.get("can_manage_roles") == "1"
            role.can_manage_integrations = request.form.get("can_manage_integrations") == "1"
            db.session.commit()
            flash(f"Role '{role.name}' updated.", "success")
            return redirect(url_for("tenant_portal.portal_roles", slug=slug))

    return render_template("tenant_role_form.html", tenant=tenant, slug=slug,
                           errors=errors, editing=role, tenant_user=g.tenant_user)


@tenant_portal.route("/<slug>/roles/<int:role_id>/delete/", methods=["POST"])
@tenant_admin_required
def portal_role_delete(slug, role_id):
    """Delete a role. Cannot delete if users are assigned to it."""
    from app import db
    tenant = _get_tenant_or_404(slug)
    role = db.session.get(TenantRole, role_id)
    if not role or role.tenant_id != tenant.id:
        abort(404)
    if role.users:
        flash(f"Cannot delete '{role.name}' — {len(role.users)} user(s) still assigned.", "danger")
        return redirect(url_for("tenant_portal.portal_roles", slug=slug))
    db.session.delete(role)
    db.session.commit()
    flash(f"Role '{role.name}' deleted.", "success")
    return redirect(url_for("tenant_portal.portal_roles", slug=slug))


# ── Integration catalog (channel definitions) ─────────────────────────────────

CHANNEL_CATALOG = {
    "amazon": {
        "name": "Amazon",
        "category": "marketplace",
        "description": "Sync orders from Amazon Seller Central via SP-API.",
        "color": "#FF9900",
        "icon_text": "AMZ",
        "fields": [
            {"key": "seller_id",  "label": "Seller ID",     "type": "text",     "placeholder": "A1B2C3D4E5F6G7", "required": True},
            {"key": "api_key",    "label": "Client ID (SP-API)", "type": "text", "placeholder": "amzn1.application-oa2-client.xxx", "required": True},
            {"key": "api_secret", "label": "Client Secret", "type": "password", "placeholder": "", "required": True},
            {"key": "store_url",  "label": "Marketplace",   "type": "select",
             "options": ["IN", "US", "UK", "AE", "DE", "FR", "IT", "ES", "CA", "AU"],
             "placeholder": "IN", "required": True},
        ],
    },
    "flipkart": {
        "name": "Flipkart",
        "category": "marketplace",
        "description": "Pull orders from Flipkart Seller Hub via Flipkart API.",
        "color": "#2874F0",
        "icon_text": "FK",
        "fields": [
            {"key": "seller_id",  "label": "Seller ID",     "type": "text",     "placeholder": "YourFlipkartSellerID", "required": True},
            {"key": "api_key",    "label": "App ID",         "type": "text",     "placeholder": "flipkart-app-id", "required": True},
            {"key": "api_secret", "label": "App Secret",     "type": "password", "placeholder": "", "required": True},
        ],
    },
    "meesho": {
        "name": "Meesho",
        "category": "marketplace",
        "description": "Import orders from Meesho supplier panel.",
        "color": "#F43397",
        "icon_text": "ME",
        "fields": [
            {"key": "seller_id",  "label": "Supplier ID",   "type": "text",     "placeholder": "YourMeeshoSupplierID", "required": True},
            {"key": "api_key",    "label": "API Key",        "type": "text",     "placeholder": "", "required": True},
        ],
    },
    "myntra": {
        "name": "Myntra",
        "category": "marketplace",
        "description": "Connect Myntra seller account to import orders.",
        "color": "#FF3F6C",
        "icon_text": "MN",
        "fields": [
            {"key": "seller_id",  "label": "Seller ID",     "type": "text",     "placeholder": "", "required": True},
            {"key": "api_key",    "label": "API Key",        "type": "text",     "placeholder": "", "required": True},
            {"key": "api_secret", "label": "API Secret",     "type": "password", "placeholder": "", "required": True},
        ],
    },
    "ajio": {
        "name": "Ajio",
        "category": "marketplace",
        "description": "Sync orders from Ajio seller portal.",
        "color": "#E4151B",
        "icon_text": "AJ",
        "fields": [
            {"key": "seller_id",  "label": "Seller ID",     "type": "text",     "placeholder": "", "required": True},
            {"key": "api_key",    "label": "Access Token",   "type": "text",     "placeholder": "", "required": True},
        ],
    },
    "shopify": {
        "name": "Shopify",
        "category": "ecommerce",
        "description": "Connect your Shopify store to import orders automatically.",
        "color": "#96BF48",
        "icon_text": "SH",
        "fields": [
            {"key": "store_url",  "label": "Store URL",      "type": "text",     "placeholder": "mystore.myshopify.com", "required": True},
            {"key": "api_key",    "label": "Admin API Access Token", "type": "text", "placeholder": "shpat_xxx", "required": True},
            {"key": "api_secret", "label": "API Secret Key", "type": "password", "placeholder": "", "required": False},
        ],
    },
    "woocommerce": {
        "name": "WooCommerce",
        "category": "ecommerce",
        "description": "Import orders from your WooCommerce / WordPress store.",
        "color": "#7F54B3",
        "icon_text": "WC",
        "fields": [
            {"key": "store_url",  "label": "Store URL",      "type": "text",     "placeholder": "https://mystore.com", "required": True},
            {"key": "api_key",    "label": "Consumer Key",   "type": "text",     "placeholder": "ck_xxx", "required": True},
            {"key": "api_secret", "label": "Consumer Secret","type": "password", "placeholder": "cs_xxx", "required": True},
        ],
    },
    "opencart": {
        "name": "OpenCart",
        "category": "ecommerce",
        "description": "Sync orders from your OpenCart store via REST API.",
        "color": "#23ACDE",
        "icon_text": "OC",
        "fields": [
            {"key": "store_url",  "label": "Store URL",      "type": "text",     "placeholder": "https://mystore.com", "required": True},
            {"key": "api_key",    "label": "API Username",   "type": "text",     "placeholder": "", "required": True},
            {"key": "api_secret", "label": "API Key",        "type": "password", "placeholder": "", "required": True},
        ],
    },
}

# Carrier-specific field labels (overrides generic labels)
CARRIER_FIELD_LABELS = {
    "DELHIVERY": {
        "api_key": "API Token",
        "api_secret": "N/A (leave blank)",
        "account_code": "Client Name",
        "pickup_location": "Default Pickup Location",
    },
    "BLUEDART": {
        "api_key": "License Key",
        "api_secret": "API Password",
        "account_code": "Login ID",
        "pickup_location": "Pickup Profile Name",
    },
    "DTDC": {
        "api_key": "API Key",
        "api_secret": "API Secret",
        "account_code": "Customer Code",
        "pickup_location": "Default Pickup Pincode",
    },
    "EKART": {
        "api_key": "Client ID",
        "api_secret": "Client Secret",
        "account_code": "Facility Code",
        "pickup_location": "Pickup Pincode",
    },
    "FEDEX": {
        "api_key": "API Key",
        "api_secret": "API Secret",
        "account_code": "Account Number",
        "pickup_location": "Meter Number",
    },
}
_DEFAULT_CARRIER_LABELS = {
    "api_key": "API Key / Token",
    "api_secret": "API Secret / Password",
    "account_code": "Account Code",
    "pickup_location": "Default Pickup Location",
}


def _integration_required(f):
    """Require can_manage_integrations permission."""
    @wraps(f)
    def decorated(slug, *args, **kwargs):
        user = _current_tenant_user(slug)
        if not user:
            flash("Please log in.", "warning")
            return redirect(url_for("tenant_portal.portal_login", slug=slug))
        if not user.can_manage_integrations:
            flash("You don't have permission to manage integrations.", "danger")
            return redirect(url_for("tenant_portal.portal_dashboard", slug=slug))
        g.tenant_user = user
        return f(slug, *args, **kwargs)
    return decorated


# ── Integrations overview ─────────────────────────────────────────────────────

@tenant_portal.route("/<slug>/integrations/")
@_integration_required
def portal_integrations(slug):
    """Integrations hub — carriers + channels."""
    from app import db
    from app.models import Carrier, TenantCarrierConfig, TenantChannelIntegration

    tenant = _get_tenant_or_404(slug)

    # Build carrier list with current config per tenant
    all_carriers = db.session.query(Carrier).order_by(Carrier.name).all()
    carrier_configs = {
        cc.carrier_id: cc
        for cc in db.session.query(TenantCarrierConfig).filter_by(tenant_id=tenant.id).all()
    }
    carriers_data = [
        {"carrier": c, "config": carrier_configs.get(c.id)}
        for c in all_carriers
    ]

    # Build channel list with current config per tenant
    channel_configs = {
        ci.channel_key: ci
        for ci in db.session.query(TenantChannelIntegration).filter_by(tenant_id=tenant.id).all()
    }
    channels_data = {
        key: {"meta": meta, "config": channel_configs.get(key)}
        for key, meta in CHANNEL_CATALOG.items()
    }
    marketplaces = {k: v for k, v in channels_data.items() if v["meta"]["category"] == "marketplace"}
    ecommerce    = {k: v for k, v in channels_data.items() if v["meta"]["category"] == "ecommerce"}

    return render_template(
        "tenant_integrations.html",
        tenant=tenant, slug=slug,
        carriers_data=carriers_data,
        marketplaces=marketplaces,
        ecommerce=ecommerce,
        tenant_user=g.tenant_user,
    )


# ── Carrier configuration ─────────────────────────────────────────────────────

@tenant_portal.route("/<slug>/integrations/carriers/<int:carrier_id>/", methods=["GET", "POST"])
@_integration_required
def portal_carrier_config(slug, carrier_id):
    """Configure a shipping carrier for this tenant."""
    from app import db
    from app.models import Carrier, TenantCarrierConfig

    tenant = _get_tenant_or_404(slug)
    carrier = db.session.get(Carrier, carrier_id)
    if not carrier:
        abort(404)

    config = db.session.query(TenantCarrierConfig).filter_by(
        tenant_id=tenant.id, carrier_id=carrier_id).first()

    labels = CARRIER_FIELD_LABELS.get(carrier.code, _DEFAULT_CARRIER_LABELS)

    if request.method == "POST":
        if config is None:
            config = TenantCarrierConfig(tenant_id=tenant.id, carrier_id=carrier_id)
            db.session.add(config)

        config.is_enabled     = request.form.get("is_enabled") == "1"
        config.api_key        = request.form.get("api_key", "").strip() or None
        config.api_secret     = request.form.get("api_secret", "").strip() or None
        config.account_code   = request.form.get("account_code", "").strip() or None
        config.pickup_location= request.form.get("pickup_location", "").strip() or None
        from datetime import datetime as _dt
        config.updated_at = _dt.utcnow()
        db.session.commit()
        flash(f"{carrier.name} configuration saved.", "success")
        return redirect(url_for("tenant_portal.portal_integrations", slug=slug))

    return render_template(
        "tenant_carrier_config.html",
        tenant=tenant, slug=slug,
        carrier=carrier, config=config,
        labels=labels,
        tenant_user=g.tenant_user,
    )


# ── Channel configuration ─────────────────────────────────────────────────────

@tenant_portal.route("/<slug>/integrations/channels/<channel_key>/", methods=["GET", "POST"])
@_integration_required
def portal_channel_config(slug, channel_key):
    """Configure a marketplace / e-commerce channel for this tenant."""
    from app import db
    from app.models import TenantChannelIntegration

    if channel_key not in CHANNEL_CATALOG:
        abort(404)

    tenant = _get_tenant_or_404(slug)
    meta = CHANNEL_CATALOG[channel_key]
    config = db.session.query(TenantChannelIntegration).filter_by(
        tenant_id=tenant.id, channel_key=channel_key).first()

    if request.method == "POST":
        if config is None:
            config = TenantChannelIntegration(tenant_id=tenant.id, channel_key=channel_key)
            db.session.add(config)

        config.is_enabled = request.form.get("is_enabled") == "1"
        config.store_url  = request.form.get("store_url", "").strip() or None
        config.seller_id  = request.form.get("seller_id", "").strip() or None
        config.api_key    = request.form.get("api_key", "").strip() or None
        # Keep existing secret if blank submitted (don't overwrite with empty)
        new_secret = request.form.get("api_secret", "").strip()
        if new_secret:
            config.api_secret = new_secret
        from datetime import datetime as _dt
        config.updated_at = _dt.utcnow()
        db.session.commit()
        flash(f"{meta['name']} integration saved.", "success")
        return redirect(url_for("tenant_portal.portal_integrations", slug=slug))

    return render_template(
        "tenant_channel_config.html",
        tenant=tenant, slug=slug,
        channel_key=channel_key, meta=meta,
        config=config,
        tenant_user=g.tenant_user,
    )


# ── Wallet ────────────────────────────────────────────────────────────────────

@tenant_portal.route("/<slug>/wallet/")
@tenant_login_required
def portal_wallet(slug):
    """Display wallet balance and transaction history."""
    from app import db

    tenant = _get_tenant_or_404(slug)
    wallet = db.session.query(Wallet).filter_by(tenant_id=tenant.id).first()

    # Create wallet on first visit if missing
    if not wallet:
        wallet = Wallet(tenant_id=tenant.id, balance_tokens=0)
        db.session.add(wallet)
        db.session.commit()

    page = request.args.get("page", 1, type=int)
    per_page = 20
    txn_query = (
        db.session.query(WalletTransaction)
        .filter(WalletTransaction.wallet_id == wallet.id)
        .order_by(WalletTransaction.created_at.desc())
    )
    total = txn_query.count()
    transactions = txn_query.offset((page - 1) * per_page).limit(per_page).all()

    return render_template(
        "tenant_wallet.html",
        tenant=tenant, slug=slug,
        wallet=wallet,
        transactions=transactions,
        page=page,
        total=total,
        per_page=per_page,
        pages=(total + per_page - 1) // per_page,
        tenant_user=g.tenant_user,
        active_page="wallet",
        offers=db.session.query(RechargeOffer)
               .filter_by(is_active=True)
               .order_by(RechargeOffer.sort_order.asc())
               .all(),
    )


@tenant_portal.route("/<slug>/wallet/recharge/", methods=["POST"])
@tenant_admin_required
def portal_wallet_recharge(slug):
    """Credit tokens to the wallet (admin only)."""
    from app import db
    from datetime import datetime as _dt

    tenant = _get_tenant_or_404(slug)
    wallet = db.session.query(Wallet).filter_by(tenant_id=tenant.id).first()
    if not wallet:
        wallet = Wallet(tenant_id=tenant.id, balance_tokens=0)
        db.session.add(wallet)
        db.session.flush()

    try:
        tokens = int(request.form.get("tokens", 0))
        if tokens <= 0:
            raise ValueError
    except (ValueError, TypeError):
        flash("Please enter a valid token amount (positive integer).", "danger")
        return redirect(url_for("tenant_portal.portal_wallet", slug=slug))

    wallet.balance_tokens += tokens
    wallet.updated_at = _dt.utcnow()
    db.session.add(WalletTransaction(
        wallet_id=wallet.id,
        transaction_type=WalletTransactionType.CREDIT,
        tokens=tokens,
        description=request.form.get("description", "Manual recharge").strip() or "Manual recharge",
    ))
    db.session.commit()
    flash(f"Wallet recharged with {tokens} token(s). New balance: {wallet.balance_tokens} tokens.", "success")
    return redirect(url_for("tenant_portal.portal_wallet", slug=slug))


# ── Razorpay Payment Routes ───────────────────────────────────────────────────

@tenant_portal.route("/<slug>/wallet/order/", methods=["POST"])
@tenant_login_required
def portal_wallet_create_order(slug):
    """Create a Razorpay order for the selected recharge offer. Returns JSON."""
    import razorpay
    from flask import current_app, jsonify
    from app import db

    tenant = _get_tenant_or_404(slug)
    offer_id = request.form.get("offer_id", type=int)
    offer = db.session.get(RechargeOffer, offer_id) if offer_id else None
    if not offer or not offer.is_active:
        return jsonify({"error": "Invalid or inactive offer"}), 400

    wallet = db.session.query(Wallet).filter_by(tenant_id=tenant.id).first()
    if not wallet:
        wallet = Wallet(tenant_id=tenant.id, balance_tokens=0)
        db.session.add(wallet)
        db.session.flush()

    client = razorpay.Client(auth=(
        current_app.config["RAZORPAY_KEY_ID"],
        current_app.config["RAZORPAY_KEY_SECRET"],
    ))
    amount_paise = offer.price_inr * 100  # Razorpay uses paise
    rz_order = client.order.create({
        "amount": amount_paise,
        "currency": "INR",
        "payment_capture": 1,
        "notes": {
            "tenant_slug": slug,
            "offer_id": str(offer.id),
            "tokens": str(offer.tokens),
        },
    })

    recharge = WalletRecharge(
        wallet_id=wallet.id,
        offer_id=offer.id,
        amount_inr=offer.price_inr,
        tokens=offer.tokens,
        razorpay_order_id=rz_order["id"],
        status=PaymentStatus.PENDING,
    )
    db.session.add(recharge)
    db.session.commit()

    return jsonify({
        "order_id": rz_order["id"],
        "amount": amount_paise,
        "currency": "INR",
        "key": current_app.config["RAZORPAY_KEY_ID"],
        "name": tenant.name,
        "description": f"{offer.tokens} tokens — {offer.name}",
        "recharge_id": recharge.id,
    })


@tenant_portal.route("/<slug>/wallet/verify/", methods=["POST"])
@tenant_login_required
def portal_wallet_verify_payment(slug):
    """Verify Razorpay payment signature and credit tokens to wallet."""
    import hmac
    import hashlib
    from flask import current_app
    from app import db
    from datetime import datetime as _dt

    tenant = _get_tenant_or_404(slug)
    razorpay_order_id   = request.form.get("razorpay_order_id", "")
    razorpay_payment_id = request.form.get("razorpay_payment_id", "")
    razorpay_signature  = request.form.get("razorpay_signature", "")

    # Verify HMAC-SHA256 signature
    key_secret = current_app.config["RAZORPAY_KEY_SECRET"].encode("utf-8")
    message = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected_signature = hmac.new(key_secret, message, hashlib.sha256).hexdigest()

    recharge = db.session.query(WalletRecharge).filter_by(
        razorpay_order_id=razorpay_order_id
    ).first()

    if not recharge or not hmac.compare_digest(expected_signature, razorpay_signature):
        if recharge:
            recharge.status = PaymentStatus.FAILED
            recharge.updated_at = _dt.utcnow()
            db.session.commit()
        flash("Payment verification failed. Please contact support.", "danger")
        return redirect(url_for("tenant_portal.portal_wallet", slug=slug))

    # Already processed? (idempotency guard)
    if recharge.status == PaymentStatus.SUCCESS:
        flash("This payment has already been applied.", "info")
        return redirect(url_for("tenant_portal.portal_wallet", slug=slug))

    # Credit tokens
    recharge.razorpay_payment_id = razorpay_payment_id
    recharge.razorpay_signature  = razorpay_signature
    recharge.status              = PaymentStatus.SUCCESS
    recharge.updated_at          = _dt.utcnow()

    wallet = recharge.wallet
    wallet.balance_tokens += recharge.tokens
    wallet.updated_at = _dt.utcnow()

    offer_name = recharge.offer.name if recharge.offer else "custom"
    db.session.add(WalletTransaction(
        wallet_id=wallet.id,
        transaction_type=WalletTransactionType.CREDIT,
        tokens=recharge.tokens,
        description=f"Razorpay recharge — {offer_name} (₹{recharge.amount_inr})",
        reference_id=razorpay_payment_id,
    ))
    db.session.commit()

    flash(
        f"Payment successful! {recharge.tokens} tokens added to your wallet. "
        f"New balance: {wallet.balance_tokens} tokens.",
        "success",
    )
    return redirect(url_for("tenant_portal.portal_wallet", slug=slug))


# ── Recharge Payment History ──────────────────────────────────────────────────

@tenant_portal.route("/<slug>/wallet/recharges/")
@tenant_login_required
def portal_wallet_recharge_history(slug):
    """Paginated list of all Razorpay recharge attempts for this tenant."""
    from app import db

    tenant = _get_tenant_or_404(slug)
    wallet = db.session.query(Wallet).filter_by(tenant_id=tenant.id).first()
    page = request.args.get("page", 1, type=int)
    per_page = 20

    if wallet:
        q = (
            db.session.query(WalletRecharge)
            .filter(WalletRecharge.wallet_id == wallet.id)
            .order_by(WalletRecharge.created_at.desc())
        )
        total = q.count()
        recharges = q.offset((page - 1) * per_page).limit(per_page).all()
    else:
        total, recharges = 0, []

    return render_template(
        "tenant_recharge_history.html",
        tenant=tenant, slug=slug,
        wallet=wallet,
        recharges=recharges,
        page=page,
        total=total,
        per_page=per_page,
        pages=(total + per_page - 1) // per_page if total else 1,
        tenant_user=g.tenant_user,
        active_page="wallet",
    )


# ── Tenant Settings ───────────────────────────────────────────────────────────

def _get_or_create_notif_config(db, tenant_id):
    cfg = db.session.query(TenantNotificationConfig).filter_by(tenant_id=tenant_id).first()
    if not cfg:
        cfg = TenantNotificationConfig(tenant_id=tenant_id)
        db.session.add(cfg)
        db.session.flush()
    return cfg


@tenant_portal.route("/<slug>/settings/whatsapp/", methods=["GET", "POST"])
@tenant_admin_required
def portal_settings_whatsapp(slug):
    """Configure WhatsApp Business API for outbound shipment notifications."""
    from app import db

    tenant = _get_tenant_or_404(slug)
    cfg = _get_or_create_notif_config(db, tenant.id)

    if request.method == "POST":
        cfg.wa_enabled    = request.form.get("wa_enabled") == "1"
        cfg.wa_api_token  = request.form.get("wa_api_token", "").strip() or None
        cfg.wa_phone_from = request.form.get("wa_phone_from", "").strip() or None
        cfg.wa_api_url    = request.form.get("wa_api_url", "").strip() or None
        cfg.wa_template   = request.form.get("wa_template", "").strip() or None
        cfg.notify_booked           = request.form.get("notify_booked") == "1"
        cfg.notify_picked_up        = request.form.get("notify_picked_up") == "1"
        cfg.notify_in_transit       = request.form.get("notify_in_transit") == "1"
        cfg.notify_out_for_delivery = request.form.get("notify_out_for_delivery") == "1"
        cfg.notify_delivered        = request.form.get("notify_delivered") == "1"
        cfg.notify_exception        = request.form.get("notify_exception") == "1"
        from datetime import datetime as _dt
        cfg.updated_at = _dt.utcnow()
        db.session.commit()
        flash("WhatsApp settings saved.", "success")
        return redirect(url_for("tenant_portal.portal_settings_whatsapp", slug=slug))

    return render_template(
        "tenant_settings_whatsapp.html",
        tenant=tenant, slug=slug,
        cfg=cfg,
        tenant_user=g.tenant_user,
        active_page="settings",
    )


@tenant_portal.route("/<slug>/settings/email/", methods=["GET", "POST"])
@tenant_admin_required
def portal_settings_email(slug):
    """Configure SMTP email for outbound shipment notifications."""
    from app import db

    tenant = _get_tenant_or_404(slug)
    cfg = _get_or_create_notif_config(db, tenant.id)

    if request.method == "POST":
        cfg.email_enabled      = request.form.get("email_enabled") == "1"
        cfg.smtp_host          = request.form.get("smtp_host", "").strip() or None
        try:
            cfg.smtp_port = int(request.form.get("smtp_port") or 587)
        except ValueError:
            cfg.smtp_port = 587
        cfg.smtp_use_tls       = request.form.get("smtp_use_tls") == "1"
        cfg.smtp_username      = request.form.get("smtp_username", "").strip() or None
        new_pass = request.form.get("smtp_password", "").strip()
        if new_pass:
            cfg.smtp_password = new_pass   # only overwrite if new password submitted
        cfg.email_from_name    = request.form.get("email_from_name", "").strip() or None
        cfg.email_from_address = request.form.get("email_from_address", "").strip() or None
        from datetime import datetime as _dt
        cfg.updated_at = _dt.utcnow()
        db.session.commit()
        flash("Email settings saved.", "success")
        return redirect(url_for("tenant_portal.portal_settings_email", slug=slug))

    return render_template(
        "tenant_settings_email.html",
        tenant=tenant, slug=slug,
        cfg=cfg,
        tenant_user=g.tenant_user,
        active_page="settings",
    )


@tenant_portal.route("/<slug>/settings/logo/", methods=["GET", "POST"])
@tenant_admin_required
def portal_settings_logo(slug):
    """Upload or update the tenant brand logo."""
    from app import db
    import os
    from werkzeug.utils import secure_filename

    tenant = _get_tenant_or_404(slug)

    ALLOWED = {"png", "jpg", "jpeg", "gif", "webp", "svg"}
    UPLOAD_DIR = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "static", "uploads", "logos"
    )
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    if request.method == "POST":
        logo_file = request.files.get("logo_file")
        logo_url_manual = request.form.get("logo_url", "").strip()

        if logo_file and logo_file.filename:
            ext = logo_file.filename.rsplit(".", 1)[-1].lower()
            if ext not in ALLOWED:
                flash("Unsupported file type. Use PNG, JPG, GIF, WEBP or SVG.", "danger")
                return redirect(url_for("tenant_portal.portal_settings_logo", slug=slug))
            filename = secure_filename(f"{slug}_logo.{ext}")
            logo_file.save(os.path.join(UPLOAD_DIR, filename))
            tenant.logo_url = f"/static/uploads/logos/{filename}"
            db.session.commit()
            flash("Logo updated successfully.", "success")
        elif logo_url_manual:
            tenant.logo_url = logo_url_manual
            db.session.commit()
            flash("Logo URL saved.", "success")
        else:
            flash("Please upload a file or enter a logo URL.", "warning")

        return redirect(url_for("tenant_portal.portal_settings_logo", slug=slug))

    return render_template(
        "tenant_settings_logo.html",
        tenant=tenant, slug=slug,
        tenant_user=g.tenant_user,
        active_page="settings",
    )


# ── Shipment Label PDF ────────────────────────────────────────────────────────

@tenant_portal.route("/<slug>/shipments/<int:shipment_id>/label/")
@tenant_login_required
def portal_shipment_label(slug, shipment_id):
    """Generate and return a printable PDF shipment label."""
    from app import db
    from app.models import Shipment
    from flask import Response
    from io import BytesIO
    from reportlab.lib.pagesizes import A6
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader

    tenant = _get_tenant_or_404(slug)
    shipment = db.session.get(Shipment, shipment_id)
    if not shipment or shipment.tenant_id != tenant.id:
        abort(404)

    buf = BytesIO()
    page_w, page_h = A6  # 105mm × 148mm
    c = canvas.Canvas(buf, pagesize=A6)

    # ── Watermark (store name, diagonal, light gray) ─────────────────────────
    c.saveState()
    c.setFont("Helvetica-Bold", 28)
    c.setFillColorRGB(0.88, 0.88, 0.88)
    c.translate(page_w / 2, page_h / 2)
    c.rotate(40)
    store_name = tenant.name
    c.drawCentredString(0, 0, store_name)
    c.restoreState()

    # ── Border ───────────────────────────────────────────────────────────────
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(1.5)
    c.rect(5 * mm, 5 * mm, page_w - 10 * mm, page_h - 10 * mm)

    # ── Header bar ───────────────────────────────────────────────────────────
    c.setFillColorRGB(0.1, 0.1, 0.4)
    c.rect(5 * mm, page_h - 22 * mm, page_w - 10 * mm, 15 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(page_w / 2, page_h - 14 * mm, store_name.upper())
    c.setFont("Helvetica", 7)
    c.drawCentredString(page_w / 2, page_h - 19 * mm, "SHIPMENT LABEL")

    y = page_h - 30 * mm

    def label_val(lbl, val, y_pos, bold_val=False):
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.setFont("Helvetica", 7)
        c.drawString(8 * mm, y_pos, lbl)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica-Bold" if bold_val else "Helvetica", 8)
        c.drawString(35 * mm, y_pos, str(val) if val else "—")
        return y_pos - 6 * mm

    # ── AWB Number (large) ───────────────────────────────────────────────────
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(page_w / 2, y, shipment.awb_number)
    y -= 8 * mm

    # Divider
    c.setStrokeColorRGB(0.6, 0.6, 0.6)
    c.line(8 * mm, y, page_w - 8 * mm, y)
    y -= 5 * mm

    # ── Fields ───────────────────────────────────────────────────────────────
    y = label_val("Carrier:",      shipment.carrier.name if shipment.carrier else None, y)
    y = label_val("Ref #:",        shipment.reference_number, y)
    y = label_val("Status:",       shipment.status.value.replace("_", " ").title(), y, bold_val=True)

    c.setStrokeColorRGB(0.6, 0.6, 0.6)
    c.line(8 * mm, y, page_w - 8 * mm, y)
    y -= 5 * mm

    y = label_val("From:",         shipment.origin_city, y)
    y = label_val("To:",           shipment.destination_city, y)
    y = label_val("Pincode:",      shipment.destination_pincode, y)

    # Address (wrap if needed)
    addr = shipment.destination_address or ""
    if len(addr) > 35:
        addr = addr[:35] + "…"
    y = label_val("Address:",      addr, y)

    c.line(8 * mm, y, page_w - 8 * mm, y)
    y -= 5 * mm

    y = label_val("Consignee:",    shipment.consignee_name, y)
    y = label_val("Phone:",        shipment.consignee_phone, y)
    y = label_val("Weight:",       f"{shipment.weight_kg} kg" if shipment.weight_kg else None, y)
    y = label_val("Dimensions:",   shipment.dimensions_cm, y)

    if shipment.estimated_delivery:
        y = label_val("EDD:", shipment.estimated_delivery.strftime("%d %b %Y"), y)

    # ── Footer ───────────────────────────────────────────────────────────────
    c.setFillColorRGB(0.4, 0.4, 0.4)
    c.setFont("Helvetica", 6)
    from datetime import datetime as _dt
    c.drawCentredString(page_w / 2, 8 * mm,
                        f"Printed on {_dt.utcnow().strftime('%d %b %Y %H:%M')} UTC  |  {store_name}")

    c.save()
    buf.seek(0)
    filename = f"label_{shipment.awb_number}.pdf"
    return Response(
        buf.read(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"inline; filename={filename}"},
    )

