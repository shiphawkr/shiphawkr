"""
ShipHawk Database Models
========================
All SQLAlchemy models used across the application.
"""

import enum
from datetime import datetime

from flask_appbuilder import Model
from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    Boolean,
    Float,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship


# ── Enumerations ──────────────────────────────────────────────────────────────

class ShipmentStatus(enum.Enum):
    BOOKED = "booked"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    EXCEPTION = "exception"
    RETURNED = "returned"
    LOST = "lost"


class AlertType(enum.Enum):
    EMAIL = "email"
    TEAMS = "teams"
    BOTH = "both"


class WalletTransactionType(enum.Enum):
    CREDIT = "credit"
    DEBIT  = "debit"


class PaymentStatus(enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED  = "failed"


class AlertStatus(enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


# ── Models ────────────────────────────────────────────────────────────────────

class Tenant(Model):
    """
    A B2B client / store on the platform.
    Each tenant gets their own subdomain: abc.shiphawkr.com
    Master account at shiphawkr.com sees ALL tenants' data.
    """
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False)          # e.g. "ABC Logistics Pvt Ltd"
    subdomain = Column(String(50), nullable=False, unique=True, index=True)  # e.g. "abc"
    logo_url = Column(String(500), nullable=True)       # optional branding
    contact_email = Column(String(200), nullable=True)
    plan = Column(String(30), default="basic")          # basic / pro / enterprise
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipments = relationship("Shipment", back_populates="tenant", lazy="dynamic")
    tenant_roles = relationship("TenantRole", back_populates="tenant", lazy="dynamic")
    tenant_users = relationship("TenantUser", back_populates="tenant", lazy="dynamic")
    carrier_configs = relationship("TenantCarrierConfig", back_populates="tenant", lazy="dynamic")
    channel_integrations = relationship("TenantChannelIntegration", back_populates="tenant", lazy="dynamic")
    wallet = relationship("Wallet", back_populates="tenant", uselist=False)
    notification_config = relationship(
        "TenantNotificationConfig", back_populates="tenant", uselist=False
    )

    def __repr__(self):
        return f"{self.name} ({self.subdomain})"


class TenantRole(Model):
    """
    A role within a tenant's portal (e.g. Admin, Manager, Viewer).
    Controls what the tenant's team members can see/do.
    """
    __tablename__ = "tenant_roles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_role_name"),
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(50), nullable=False)
    # Permissions
    can_view_shipments = Column(Boolean, default=True)
    can_track = Column(Boolean, default=True)
    can_manage_users = Column(Boolean, default=False)   # create/edit/delete team users
    can_manage_roles = Column(Boolean, default=False)   # create/edit/delete roles
    can_manage_integrations = Column(Boolean, default=False)  # configure carriers & channels

    created_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="tenant_roles")
    users = relationship("TenantUser", back_populates="role")

    def __repr__(self):
        return self.name


class TenantUser(Model):
    """
    A team member of a specific tenant (separate from FAB master users).
    Tenant admins can create/manage these users within their portal.
    """
    __tablename__ = "tenant_users"
    __table_args__ = (
        UniqueConstraint("email", "tenant_id", name="uq_tenant_user_email"),
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey("tenant_roles.id"), nullable=True)
    email = Column(String(200), nullable=False)
    password_hash = Column(String(256), nullable=False)
    name = Column(String(150), nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)           # tenant super-admin flag
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

    tenant = relationship("Tenant", back_populates="tenant_users")
    role = relationship("TenantRole", back_populates="users")

    def set_password(self, password):
        from werkzeug.security import generate_password_hash
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        from werkzeug.security import check_password_hash
        return check_password_hash(self.password_hash, password)

    @property
    def can_manage_users(self):
        return self.is_admin or (self.role and self.role.can_manage_users)

    @property
    def can_manage_roles(self):
        return self.is_admin or (self.role and self.role.can_manage_roles)

    @property
    def can_view_shipments(self):
        return self.role is None or self.role.can_view_shipments

    @property
    def can_manage_integrations(self):
        return self.is_admin or (self.role and self.role.can_manage_integrations)

    def __repr__(self):
        return f"{self.name} <{self.email}>"


class TenantCarrierConfig(Model):
    """
    Per-tenant configuration for a shipping carrier.
    Stores API credentials and enables/disables the carrier for that tenant.
    """
    __tablename__ = "tenant_carrier_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "carrier_id", name="uq_tenant_carrier"),
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    carrier_id = Column(Integer, ForeignKey("carriers.id"), nullable=False)
    is_enabled = Column(Boolean, default=False)
    api_key = Column(String(500), nullable=True)       # API token / license key
    api_secret = Column(String(500), nullable=True)    # API secret / password
    account_code = Column(String(200), nullable=True)  # customer code / login ID
    pickup_location = Column(String(300), nullable=True)  # default pickup address
    config_json = Column(JSON, nullable=True)          # carrier-specific extras
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="carrier_configs")
    carrier = relationship("Carrier")

    def __repr__(self):
        return f"{self.carrier.name} config for {self.tenant.subdomain}"


class TenantChannelIntegration(Model):
    """
    Third-party marketplace / e-commerce channel integration per tenant.
    Channels: Amazon, Flipkart, Meesho, Shopify, WooCommerce, Myntra, Ajio.
    """
    __tablename__ = "tenant_channel_integrations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "channel_key", name="uq_tenant_channel"),
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    channel_key = Column(String(50), nullable=False)       # e.g. "amazon", "shopify"
    is_enabled = Column(Boolean, default=False)
    store_url = Column(String(500), nullable=True)         # Shopify/WooCommerce store URL
    seller_id = Column(String(200), nullable=True)         # Amazon/Flipkart seller ID
    api_key = Column(String(500), nullable=True)           # Client ID / API key
    api_secret = Column(String(500), nullable=True)        # Client secret / API secret
    config_json = Column(JSON, nullable=True)              # channel-specific extras
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="channel_integrations")

    def __repr__(self):
        return f"{self.channel_key} for {self.tenant.subdomain}"


class Carrier(Model):
    """A shipping carrier (e.g. Delhivery, BlueDart, DTDC)."""
    __tablename__ = "carriers"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)
    code = Column(String(30), nullable=False, unique=True)
    tracking_url_template = Column(String(500), nullable=True)
    api_endpoint = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipments = relationship("Shipment", back_populates="carrier", lazy="dynamic")

    def __repr__(self):
        return self.name


class Shipment(Model):
    """A shipment tracked via AWB number, scoped to a tenant."""
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, index=True)
    carrier_id = Column(Integer, ForeignKey("carriers.id"), nullable=True)
    awb_number = Column(String(100), nullable=False, unique=True, index=True)
    reference_number = Column(String(100), nullable=True, index=True)  # order/invoice ref
    status = Column(
        Enum(ShipmentStatus), default=ShipmentStatus.BOOKED, nullable=False, index=True
    )
    # Consignee details
    consignee_name = Column(String(150), nullable=True)
    consignee_phone = Column(String(30), nullable=True)
    consignee_email = Column(String(200), nullable=True)
    # Address
    origin_city = Column(String(100), nullable=True)
    destination_city = Column(String(100), nullable=True)
    destination_pincode = Column(String(20), nullable=True)
    destination_address = Column(String(500), nullable=True)
    # Package
    weight_kg = Column(Float, nullable=True)
    dimensions_cm = Column(String(50), nullable=True)  # LxWxH
    # Delivery
    estimated_delivery = Column(DateTime, nullable=True)
    actual_delivery = Column(DateTime, nullable=True)
    # Tracking sync
    last_synced_at = Column(DateTime, nullable=True)
    raw_tracking_response = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    carrier = relationship("Carrier", back_populates="shipments")
    tenant = relationship("Tenant", back_populates="shipments")
    checkpoints = relationship(
        "TrackingCheckpoint",
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="TrackingCheckpoint.event_time.desc()",
    )
    alerts = relationship(
        "Alert", back_populates="shipment", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return self.awb_number

    @property
    def latest_checkpoint(self):
        return self.checkpoints[0] if self.checkpoints else None


class TrackingCheckpoint(Model):
    """A single tracking event / checkpoint for a shipment."""
    __tablename__ = "tracking_checkpoints"

    id = Column(Integer, primary_key=True)
    shipment_id = Column(Integer, ForeignKey("shipments.id"), nullable=False)
    event_time = Column(DateTime, nullable=False, index=True)
    location = Column(String(200), nullable=True)
    status_code = Column(String(50), nullable=True)
    description = Column(Text, nullable=False)
    is_notified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipment = relationship("Shipment", back_populates="checkpoints")

    def __repr__(self):
        return f"{self.status_code} @ {self.location}"


class Alert(Model):
    """An outbound notification sent for a shipment status change."""
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True)
    shipment_id = Column(Integer, ForeignKey("shipments.id"), nullable=False)
    alert_type = Column(Enum(AlertType), default=AlertType.EMAIL, nullable=False)
    status = Column(Enum(AlertStatus), default=AlertStatus.PENDING, nullable=False)
    recipient = Column(String(200), nullable=True)
    subject = Column(String(300), nullable=True)
    body = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipment = relationship("Shipment", back_populates="alerts")

    def __repr__(self):
        return f"Alert({self.alert_type.value}) -> {self.recipient}"


# ── Wallet Models ─────────────────────────────────────────────────────────────

class Wallet(Model):
    """Token wallet per tenant. 1 token = 1 shipment booking."""
    __tablename__ = "wallets"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), unique=True, nullable=False)
    balance_tokens = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="wallet")
    transactions = relationship(
        "WalletTransaction",
        back_populates="wallet",
        order_by="WalletTransaction.created_at.desc()",
        cascade="all, delete-orphan",
    )
    recharges = relationship(
        "WalletRecharge",
        back_populates="wallet",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"Wallet({self.tenant_id}, bal={self.balance_tokens})"


class WalletTransaction(Model):
    """Credit/Debit entry in a tenant wallet."""
    __tablename__ = "wallet_transactions"

    id = Column(Integer, primary_key=True)
    wallet_id = Column(Integer, ForeignKey("wallets.id"), nullable=False)
    transaction_type = Column(Enum(WalletTransactionType), nullable=False)
    tokens = Column(Integer, nullable=False)       # always positive; type indicates direction
    description = Column(String(300), nullable=True)
    reference_id = Column(String(100), nullable=True)  # AWB number or payment reference
    created_at = Column(DateTime, default=datetime.utcnow)

    wallet = relationship("Wallet", back_populates="transactions")

    def __repr__(self):
        return f"WalletTransaction({self.transaction_type.value}, {self.tokens})"


# ── Recharge Offers (master admin manages these) ──────────────────────────────

class RechargeOffer(Model):
    """
    A recharge plan created by the master admin.
    e.g. "Pay ₹500, Get 600 tokens (100 bonus!)"
    """
    __tablename__ = "recharge_offers"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)          # e.g. "Starter Pack"
    price_inr = Column(Integer, nullable=False)         # amount to pay in rupees
    tokens = Column(Integer, nullable=False)            # tokens credited on success
    description = Column(String(300), nullable=True)    # e.g. "Get 100 bonus tokens!"
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    recharges = relationship("WalletRecharge", back_populates="offer")

    @property
    def bonus_tokens(self):
        """Extra tokens beyond the base (1 token per rupee)."""
        return max(0, self.tokens - self.price_inr)

    def __repr__(self):
        return f"₹{self.price_inr} → {self.tokens} tokens"


class WalletRecharge(Model):
    """Payment record for a wallet top-up via Razorpay."""
    __tablename__ = "wallet_recharges"

    id = Column(Integer, primary_key=True)
    wallet_id = Column(Integer, ForeignKey("wallets.id"), nullable=False)
    offer_id = Column(Integer, ForeignKey("recharge_offers.id"), nullable=True)
    amount_inr = Column(Integer, nullable=False)
    tokens = Column(Integer, nullable=False)
    razorpay_order_id = Column(String(100), nullable=True, index=True)
    razorpay_payment_id = Column(String(100), nullable=True)
    razorpay_signature = Column(String(300), nullable=True)
    status = Column(Enum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    wallet = relationship("Wallet", back_populates="recharges")
    offer = relationship("RechargeOffer", back_populates="recharges")

    def __repr__(self):
        return f"WalletRecharge(₹{self.amount_inr}, {self.status.value})"


# ── Tenant Notification Configuration ─────────────────────────────────────────

class TenantNotificationConfig(Model):
    """
    Per-tenant WhatsApp Business API + Email SMTP configuration.
    Tenants manage this themselves from their Settings page.
    """
    __tablename__ = "tenant_notification_configs"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), unique=True, nullable=False)

    # ── WhatsApp Business (Meta Cloud API) ────────────────────────────────
    wa_enabled     = Column(Boolean, default=False)
    wa_api_url     = Column(String(500), nullable=True)    # Custom API URL (optional)
    wa_api_token   = Column(String(500), nullable=True)    # Bearer / API token
    wa_phone_from  = Column(String(50),  nullable=True)    # Sender Phone Number ID
    wa_template    = Column(String(100), nullable=True)    # Message template name

    # ── Email (SMTP) ──────────────────────────────────────────────────────
    email_enabled      = Column(Boolean, default=False)
    smtp_host          = Column(String(200), nullable=True)
    smtp_port          = Column(Integer,     default=587)
    smtp_use_tls       = Column(Boolean,     default=True)
    smtp_username      = Column(String(200), nullable=True)
    smtp_password      = Column(String(500), nullable=True)
    email_from_name    = Column(String(100), nullable=True)
    email_from_address = Column(String(200), nullable=True)

    # ── Notification triggers ─────────────────────────────────────────────
    notify_booked           = Column(Boolean, default=False)
    notify_picked_up        = Column(Boolean, default=False)
    notify_in_transit       = Column(Boolean, default=False)
    notify_out_for_delivery = Column(Boolean, default=True)
    notify_delivered        = Column(Boolean, default=True)
    notify_exception        = Column(Boolean, default=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="notification_config")

    def __repr__(self):
        return f"NotifConfig({self.tenant_id})"
