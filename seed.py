"""
Seed Script
===========
Populates the database with realistic sample data for development/testing.
Includes two sample B2B tenants (abc, xyz) for multi-tenancy testing.

Usage (from project root, with venv active):
    python seed.py

Local testing of tenants:
    http://127.0.0.1:5000/customer/list/?tenant=abc   — ABC Logistics data only
    http://127.0.0.1:5000/customer/list/?tenant=xyz   — XYZ Commerce data only
    http://127.0.0.1:5000/customer/list/              — Master (all data)
"""

import sys
import os
import random
from datetime import datetime, timedelta

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from app import create_app, db
from app.models import (
    Tenant, TenantRole, TenantUser,
    Carrier, Shipment, ShipmentStatus,
    TrackingCheckpoint,
    Wallet, WalletTransaction, WalletTransactionType,
    RechargeOffer,
)

app = create_app("development")

# ── Sample data definitions ───────────────────────────────────────────────────

TENANTS = [
    {
        "name":          "ABC Logistics Pvt Ltd",
        "subdomain":     "abc",
        "contact_email": "admin@abclogistics.in",
        "plan":          "pro",
        "is_active":     True,
    },
    {
        "name":          "XYZ Commerce Ltd",
        "subdomain":     "xyz",
        "contact_email": "admin@xyzcommerce.in",
        "plan":          "basic",
        "is_active":     True,
    },
]

CARRIERS = [
    {"name": "Delhivery", "code": "DELHIVERY", "tracking_url_template": "https://www.delhivery.com/track/package/{awb}"},
    {"name": "BlueDart",  "code": "BLUEDART",  "tracking_url_template": "https://www.bluedart.com/tracking?trackfor={awb}"},
    {"name": "DTDC",      "code": "DTDC",       "tracking_url_template": "https://www.dtdc.in/tracking.asp?agent_cd={awb}"},
    {"name": "Ekart",     "code": "EKART",      "tracking_url_template": "https://ekartlogistics.com/shipmenttrack/{awb}"},
    {"name": "FedEx",     "code": "FEDEX",      "tracking_url_template": "https://www.fedex.com/apps/fedextrack/?tracknumbers={awb}"},
]

CITIES = ["Mumbai", "Delhi", "Bangalore", "Chennai", "Hyderabad",
          "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Surat",
          "Lucknow", "Nagpur", "Indore", "Bhopal", "Vizag"]

STATUSES_PROGRESSION = [
    ("BOOKED",           "Shipment booked and AWB generated"),
    ("PICKED_UP",        "Package picked up from warehouse"),
    ("IN_TRANSIT",       "Package in transit - sorting facility"),
    ("IN_TRANSIT",       "Package arrived at destination hub"),
    ("OUT_FOR_DELIVERY", "Package out for delivery"),
    ("DELIVERED",        "Package delivered successfully"),
]

CONSIGNEES = [
    ("Priya Sharma",     "+91-9876543210", "priya.sharma@example.com"),
    ("Rahul Verma",      "+91-9123456789", "rahul.verma@example.com"),
    ("Anita Patel",      "+91-9988776655", "anita.patel@example.com"),
    ("Suresh Nair",      "+91-9871234567", "suresh.nair@example.com"),
    ("Kavitha Menon",    "+91-9765432198", "kavitha.menon@example.com"),
    ("Amit Singh",       "+91-9654321087", "amit.singh@example.com"),
    ("Deepa Reddy",      "+91-9543210976", "deepa.reddy@example.com"),
    ("Vikram Choudhary", "+91-9432109865", "vikram.c@example.com"),
    ("Sneha Iyer",       "+91-9321098754", "sneha.iyer@example.com"),
    ("Rohan Ghosh",      "+91-9210987643", "rohan.ghosh@example.com"),
]


def seed_tenants(session):
    print("  Seeding B2B tenants...")
    tenants = []
    for t in TENANTS:
        existing = session.query(Tenant).filter_by(subdomain=t["subdomain"]).first()
        if not existing:
            tenant = Tenant(**t)
            session.add(tenant)
            tenants.append(tenant)
        else:
            tenants.append(existing)
    session.commit()
    print(f"    [OK] {len(TENANTS)} tenant(s) ready.")
    return tenants


def seed_carriers(session):
    print("  Seeding carriers (global, shared across all tenants)...")
    carriers = []
    for c in CARRIERS:
        existing = session.query(Carrier).filter_by(code=c["code"]).first()
        if not existing:
            carrier = Carrier(**c)
            session.add(carrier)
            carriers.append(carrier)
        else:
            carriers.append(existing)
    session.commit()
    print(f"    [OK] {len(CARRIERS)} carrier(s) ready.")
    return session.query(Carrier).all()


def seed_shipments(session, carriers, tenants):
    print("  Seeding shipments and tracking checkpoints...")
    ship_status_map = {
        "BOOKED": ShipmentStatus.BOOKED,
        "PICKED_UP": ShipmentStatus.PICKED_UP,
        "IN_TRANSIT": ShipmentStatus.IN_TRANSIT,
        "OUT_FOR_DELIVERY": ShipmentStatus.OUT_FOR_DELIVERY,
        "DELIVERED": ShipmentStatus.DELIVERED,
    }

    abc_tenant = tenants[0]
    xyz_tenant = tenants[1]
    count = 0

    for i in range(25):
        tenant = abc_tenant if i % 2 == 0 else xyz_tenant
        carrier = random.choice(carriers)
        tenant_prefix = "ABC" if tenant.id == abc_tenant.id else "XYZ"
        awb = f"AWB{carrier.code[:3]}{tenant_prefix}{10000 + i}"

        if session.query(Shipment).filter_by(awb_number=awb).first():
            continue

        depth = random.randint(1, len(STATUSES_PROGRESSION))
        final_status_code = STATUSES_PROGRESSION[depth - 1][0]
        consignee = random.choice(CONSIGNEES)
        origin = random.choice(CITIES)
        destination = random.choice(CITIES)
        created = datetime.utcnow() - timedelta(days=random.randint(1, 30))
        edd = created + timedelta(days=random.randint(3, 7))

        s = Shipment(
            tenant_id=tenant.id,
            carrier_id=carrier.id,
            awb_number=awb,
            reference_number=f"REF-{tenant_prefix}-{10000 + i}",
            status=ship_status_map.get(final_status_code, ShipmentStatus.BOOKED),
            consignee_name=consignee[0],
            consignee_phone=consignee[1],
            consignee_email=consignee[2],
            origin_city=origin,
            destination_city=destination,
            destination_pincode=str(random.randint(100000, 999999)),
            destination_address=f"{random.randint(1,200)}, Sample Street, {destination}",
            weight_kg=round(random.uniform(0.3, 5.0), 2),
            dimensions_cm=f"{random.randint(10,40)}x{random.randint(10,30)}x{random.randint(5,20)}",
            estimated_delivery=edd,
            actual_delivery=(datetime.utcnow() if final_status_code == "DELIVERED" else None),
            last_synced_at=datetime.utcnow(),
            created_at=created,
        )
        session.add(s)
        session.flush()

        for j, (code, desc) in enumerate(STATUSES_PROGRESSION[:depth]):
            cp_time = created + timedelta(hours=j * random.randint(4, 10))
            cp = TrackingCheckpoint(
                shipment_id=s.id,
                event_time=cp_time,
                location=origin if j == 0 else (destination if j >= depth - 1 else random.choice(CITIES)),
                status_code=code,
                description=desc,
                is_notified=True,
                created_at=cp_time,
            )
            session.add(cp)
        count += 1

    session.commit()
    print(f"    [OK] {count} shipment(s) with tracking events seeded.")


def seed_tenant_rbac(session, tenants):
    """Create default roles and an admin user for each tenant."""
    print("  Seeding tenant roles and users...")

    default_roles = [
        {
            "name": "Admin",
            "can_view_shipments": True, "can_track": True,
            "can_manage_users": True, "can_manage_roles": True,
            "can_manage_integrations": True,
        },
        {
            "name": "Manager",
            "can_view_shipments": True, "can_track": True,
            "can_manage_users": False, "can_manage_roles": False,
            "can_manage_integrations": False,
        },
        {
            "name": "Viewer",
            "can_view_shipments": True, "can_track": True,
            "can_manage_users": False, "can_manage_roles": False,
            "can_manage_integrations": False,
        },
    ]

    for tenant in tenants:
        roles_created = {}
        for rd in default_roles:
            existing = session.query(TenantRole).filter_by(
                tenant_id=tenant.id, name=rd["name"]).first()
            if not existing:
                role = TenantRole(tenant_id=tenant.id, **rd)
                session.add(role)
                session.flush()
                roles_created[rd["name"]] = role
            else:
                roles_created[rd["name"]] = existing

        admin_email = f"admin@{tenant.subdomain}.shiphawkr.com"
        if not session.query(TenantUser).filter_by(
                tenant_id=tenant.id, email=admin_email).first():
            admin = TenantUser(
                tenant_id=tenant.id,
                email=admin_email,
                name=f"{tenant.name} Admin",
                is_admin=True,
                is_active=True,
            )
            admin.set_password("admin123")
            session.add(admin)

        mgr_email = f"manager@{tenant.subdomain}.shiphawkr.com"
        if not session.query(TenantUser).filter_by(
                tenant_id=tenant.id, email=mgr_email).first():
            mgr = TenantUser(
                tenant_id=tenant.id,
                email=mgr_email,
                name=f"{tenant.name} Manager",
                role_id=roles_created["Manager"].id,
                is_admin=False,
                is_active=True,
            )
            mgr.set_password("manager123")
            session.add(mgr)

        session.commit()
        print(f"    [OK] {tenant.subdomain}: roles + users ready")
        print(f"         Admin login:   {admin_email} / admin123")
        print(f"         Manager login: {mgr_email} / manager123")


def seed_wallets(session, tenants):
    """Create a wallet with 500 tokens for each tenant."""
    print("  Seeding tenant wallets...")
    for tenant in tenants:
        existing = session.query(Wallet).filter_by(tenant_id=tenant.id).first()
        if not existing:
            w = Wallet(tenant_id=tenant.id, balance_tokens=500)
            session.add(w)
            session.flush()
            session.add(WalletTransaction(
                wallet_id=w.id,
                transaction_type=WalletTransactionType.CREDIT,
                tokens=500,
                description="Initial wallet credit",
            ))
            print(f"    [OK] {tenant.subdomain}: wallet created with 500 tokens")
        else:
            print(f"    [--] {tenant.subdomain}: wallet already exists ({existing.balance_tokens} tokens)")
    session.commit()


def seed_recharge_offers(session):
    """Seed sample token recharge plans (master admin manages these)."""
    print("  Seeding recharge offers...")
    existing_count = session.query(RechargeOffer).count()
    if existing_count > 0:
        print(f"    [--] {existing_count} offer(s) already exist, skipping.")
        return

    offers = [
        {
            "name": "Starter",
            "price_inr": 199,
            "tokens": 200,
            "description": "200 shipments for \u20b9199",
            "sort_order": 1,
        },
        {
            "name": "Basic",
            "price_inr": 499,
            "tokens": 550,
            "description": "550 tokens for \u20b9499 — 50 bonus tokens!",
            "sort_order": 2,
        },
        {
            "name": "Pro",
            "price_inr": 999,
            "tokens": 1150,
            "description": "1150 tokens for \u20b9999 — 150 bonus tokens!",
            "sort_order": 3,
        },
        {
            "name": "Enterprise",
            "price_inr": 1999,
            "tokens": 2500,
            "description": "2500 tokens for \u20b91999 — 500 bonus tokens!",
            "sort_order": 4,
        },
    ]
    for o in offers:
        session.add(RechargeOffer(**o, is_active=True))
        print(f"    [OK] {o['name']}: Rs{o['price_inr']} -> {o['tokens']} tokens")
    session.commit()


def run():
    with app.app_context():
        print("\n=== ShipHawk Seed Script (B2B Multi-Tenant) ===\n")
        tenants  = seed_tenants(db.session)
        carriers = seed_carriers(db.session)
        seed_shipments(db.session, carriers, tenants)
        seed_tenant_rbac(db.session, tenants)
        seed_wallets(db.session, tenants)
        seed_recharge_offers(db.session)
        print("\n[DONE] Seed complete!")
        print("\nTenant portals (login required):")
        for t in tenants:
            print(f"  http://127.0.0.1:5000/{t.subdomain}/  ->  admin@{t.subdomain}.shiphawkr.com / admin123")
        print("\nMaster admin: http://127.0.0.1:5000/  ->  admin / admin123")
        print("\nStart the app with: python run.py\n")



if __name__ == "__main__":
    run()

