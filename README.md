# ShipHawkr — B2B Multi-Tenant Shipment Tracking Platform

A Flask + Flask-AppBuilder application that provides:
- A **master admin portal** for the platform owner (ShipHawkr) to manage all tenants and data
- **Per-tenant branded portals** accessible at `/<slug>/` (e.g. `/abc/`, `/xyz/`)
- **Per-tenant RBAC** — each tenant can create roles and manage their own team members

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Project Structure](#project-structure)
3. [Quick Start](#quick-start)
4. [Default Credentials](#default-credentials)
5. [URL Reference](#url-reference)
6. [Tenant RBAC System](#tenant-rbac-system)
7. [Adding a New Tenant](#adding-a-new-tenant)
8. [API Reference](#api-reference)
9. [Running Tests](#running-tests)

---

## Architecture Overview

```
ShipHawkr
├── Master Admin  →  http://127.0.0.1:5000/
│   ├── Flask-AppBuilder UI (full CRUD, all tenants)
│   ├── Manage Tenants (Settings > Tenants)
│   └── REST API  →  /api/v1/...
│
├── ABC Tenant    →  http://127.0.0.1:5000/abc/
│   ├── Branded portal (ABC Logistics branding)
│   ├── Login required (tenant-specific users)
│   ├── Dashboard, Shipments, Orders, Customers, Track
│   └── Team Management (Users + Roles) — admin only
│
└── XYZ Tenant    →  http://127.0.0.1:5000/xyz/
    └── Same as above, isolated data
```

**Key design decisions:**
- **Path-prefix routing** — each tenant gets `/<slug>/`, no subdomain DNS needed
- **Auto-scaling** — register a new tenant in the DB → `/<slug>/` portal works immediately
- **Data isolation** — all queries filter by `tenant_id`; tenants cannot see each other's data
- **Separate auth** — tenant users (in `tenant_users` table) are completely separate from FAB master users

---

## Project Structure

```
shiphawkrflask/
├── app/
│   ├── __init__.py          # App factory, blueprint registration, context processors
│   ├── models.py            # SQLAlchemy models (Tenant, TenantUser, TenantRole, Customer, Order, Shipment, ...)
│   ├── views.py             # FAB ModelViews (master) + tenant_portal Blueprint (tenant portals)
│   ├── api.py               # REST API endpoints (Flask-AppBuilder ModelRestApi)
│   ├── middleware.py        # before_request: detect_tenant() — path-prefix detection
│   └── templates/
│       ├── dashboard.html              # Master admin dashboard
│       ├── tracking.html               # Master public tracking
│       ├── tenant_portal_base.html     # Base layout for ALL tenant portal pages
│       ├── tenant_login.html           # Tenant login page
│       ├── tenant_dashboard.html       # Tenant dashboard (stats, chart, recent shipments)
│       ├── tenant_tracking.html        # Tenant tracking (AWB search + timeline)
│       ├── tenant_shipments.html       # Tenant shipment list (paginated)
│       ├── tenant_orders.html          # Tenant order list (paginated)
│       ├── tenant_customers.html       # Tenant customer list (paginated)
│       ├── tenant_users.html           # Team user list (admin only)
│       ├── tenant_user_form.html       # Create / edit team user
│       ├── tenant_roles.html           # Role list with permission cards (admin only)
│       └── tenant_role_form.html       # Create / edit role with permission toggles
├── tests/
│   └── test_app.py          # Pytest test suite
├── config.py                # Configuration (SQLite, FAB settings, BASE_DOMAIN)
├── run.py                   # Entry point (python run.py)
├── seed.py                  # Database seeder (tenants, users, roles, sample data)
└── requirements.txt         # Python dependencies
```

---

## Quick Start

### 1. Clone / enter project directory

```powershell
cd C:\Users\nandp\Downloads\shiphawkrflask
```

### 2. Create and activate virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Initialise the database and seed sample data

```powershell
# Build schema
python -c "from app import create_app, db; app = create_app(); app.app_context().push(); db.create_all()"

# Create master FAB admin
python -c "
from app import create_app, appbuilder
app = create_app()
with app.app_context():
    appbuilder.sm.add_user(
        username='admin', firstname='Admin', lastname='User',
        email='admin@shiphawkr.com',
        role=appbuilder.sm.find_role('Admin'),
        password='admin123')
"

# Seed tenants, roles, users, and sample orders
python seed.py
```

### 5. Start the server

```powershell
python run.py
```

Server runs at **http://127.0.0.1:5000**

---

## Default Credentials

### Master Admin (Flask-AppBuilder)

| URL | Username | Password |
|-----|----------|----------|
| http://127.0.0.1:5000/ | `admin` | `admin123` |

### ABC Logistics Tenant — http://127.0.0.1:5000/abc/

| Role | Email | Password |
|------|-------|----------|
| **Admin** (full access + team management) | `admin@abc.shiphawkr.com` | `admin123` |
| **Manager** (view all, no user management) | `manager@abc.shiphawkr.com` | `manager123` |

### XYZ Commerce Tenant — http://127.0.0.1:5000/xyz/

| Role | Email | Password |
|------|-------|----------|
| **Admin** (full access + team management) | `admin@xyz.shiphawkr.com` | `admin123` |
| **Manager** (view all, no user management) | `manager@xyz.shiphawkr.com` | `manager123` |

---

## URL Reference

### Master Admin (http://127.0.0.1:5000)

| URL | Description |
|-----|-------------|
| `/` | Master dashboard (all tenants combined) |
| `/login/` | FAB login |
| `/customer/list/` | All customers across all tenants |
| `/order/list/` | All orders |
| `/shipment/list/` | All shipments |
| `/tenant/list/` | Manage B2B tenants (Settings menu) |
| `/carrier/list/` | Manage carriers (global) |
| `/track/` | Public tracking (master) |
| `/api/v1/` | REST API root |

### Tenant Portal (http://127.0.0.1:5000/`<slug>`/)

| URL | Description | Auth Required |
|-----|-------------|---------------|
| `/<slug>/login/` | Tenant login page | No |
| `/<slug>/logout/` | Logout (POST) | No |
| `/<slug>/` | Tenant dashboard | Yes |
| `/<slug>/shipments/` | Shipment list (paginated) | Yes |
| `/<slug>/orders/` | Order list (paginated) | Yes |
| `/<slug>/customers/` | Customer list (paginated) | Yes |
| `/<slug>/track/` | AWB tracking search | Yes |
| `/<slug>/track/<awb>` | Tracking result for AWB | Yes |
| `/<slug>/users/` | Team user list | Admin only |
| `/<slug>/users/new/` | Create team user | Admin only |
| `/<slug>/users/<id>/edit/` | Edit team user | Admin only |
| `/<slug>/users/<id>/delete/` | Delete team user (POST) | Admin only |
| `/<slug>/roles/` | Role list | Admin only |
| `/<slug>/roles/new/` | Create role | Admin only |
| `/<slug>/roles/<id>/edit/` | Edit role | Admin only |
| `/<slug>/roles/<id>/delete/` | Delete role (POST) | Admin only |

---

## Tenant RBAC System

Each tenant has its own isolated set of **roles** and **users**. They are completely separate from the master FAB admin users.

### Roles

A role defines what a team member can do:

| Permission | Description |
|------------|-------------|
| `can_view_shipments` | Browse the shipments list |
| `can_view_orders` | Browse the orders list |
| `can_view_customers` | Browse the customer list |
| `can_track` | Use the AWB tracking tool |
| `can_manage_users` | Create / edit / deactivate team members |
| `can_manage_roles` | Create / edit / delete roles |

### Seeded default roles (per tenant)

| Role | Shipments | Orders | Customers | Track | Manage Users | Manage Roles |
|------|-----------|--------|-----------|-------|--------------|--------------|
| Admin | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Manager | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ |
| Viewer | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ |

### User types

- **Tenant Admin** (`is_admin=True`) — overrides all role permissions; can always manage users and roles
- **Role-based member** — permissions come from the assigned role
- **No-role member** — defaults to full view access (no management)

### Team management UI

Admin users see a **Team** dropdown in the navbar:
- **Users** → `/<slug>/users/` — list, add, edit, deactivate, delete team members
- **Roles** → `/<slug>/roles/` — role cards with permission toggles

---

## Adding a New Tenant

### Via master admin UI (recommended)

1. Log in at http://127.0.0.1:5000/
2. Go to **Settings → Tenants → Add**
3. Fill in `name`, `subdomain` (slug), email, plan
4. Save → the tenant portal at `/<subdomain>/` is immediately active

### Via Python (programmatic)

```python
from app import create_app, db
from app.models import Tenant, TenantRole, TenantUser

app = create_app()
with app.app_context():
    t = Tenant(name="QWE Exports", subdomain="qwe",
               contact_email="admin@qwe.in", plan="basic")
    db.session.add(t)
    db.session.flush()

    # Create admin role
    role = TenantRole(tenant_id=t.id, name="Admin",
                      can_view_shipments=True, can_view_orders=True,
                      can_view_customers=True, can_track=True,
                      can_manage_users=True, can_manage_roles=True)
    db.session.add(role)
    db.session.flush()

    # Create admin user
    user = TenantUser(tenant_id=t.id, name="QWE Admin",
                      email="admin@qwe.shiphawkr.com", is_admin=True)
    user.set_password("changeme123")
    db.session.add(user)
    db.session.commit()
    print("Portal: http://127.0.0.1:5000/qwe/")
```

---

## API Reference

The REST API uses JWT authentication. Obtain a token first:

```bash
curl -X POST http://127.0.0.1:5000/api/v1/security/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123","provider":"db"}'
```

Use the returned `access_token` as `Authorization: Bearer <token>` header.

### Available endpoints

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/customer/` | List customers |
| GET | `/api/v1/order/` | List orders |
| GET | `/api/v1/shipment/` | List shipments |
| GET | `/api/v1/carrier/` | List carriers |
| GET | `/api/v1/track/<awb>` | Public tracking by AWB |

---

## Running Tests

```powershell
cd C:\Users\nandp\Downloads\shiphawkrflask
.\venv\Scripts\python -m pytest tests/ -v
```

---

## Tech Stack

| Component | Version |
|-----------|---------|
| Python | 3.11 |
| Flask | 2.3.3 |
| Flask-AppBuilder | 4.5.3 |
| Flask-SQLAlchemy | 2.5.1 |
| SQLAlchemy | 1.4.54 |
| Database | SQLite (`shiphawk.db`) |
| Auth (master) | Flask-Login via FAB |
| Auth (tenants) | Custom session-based |
| Frontend | Bootstrap 4.5, Font Awesome 4.7, Chart.js 2.9 |
