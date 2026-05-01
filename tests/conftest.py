"""
conftest.py — Shared pytest fixtures
"""

import pytest
from app import create_app, db as _db
from app.models import Customer, Carrier, Order, OrderStatus, Shipment, ShipmentStatus


@pytest.fixture(scope="session")
def app():
    """Create application for testing (in-memory SQLite)."""
    _app = create_app("testing")
    with _app.app_context():
        _db.create_all()
        yield _app
        _db.drop_all()


@pytest.fixture(scope="session")
def db(app):
    return _db


@pytest.fixture(autouse=True)
def clean_db(app, db):
    """
    Re-create all tables before each test for full isolation.
    SQLite in-memory is fast enough for this approach.
    """
    with app.app_context():
        db.drop_all()
        db.create_all()
    yield
    with app.app_context():
        db.session.remove()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def sample_customer(app, db):
    with app.app_context():
        c = Customer(
            name="Test Customer",
            email="test@shiphawk.local",
            phone="+91-9000000000",
            city="Mumbai",
            country="India",
        )
        db.session.add(c)
        db.session.commit()
        db.session.refresh(c)
        yield c


@pytest.fixture()
def sample_carrier(app, db):
    with app.app_context():
        c = Carrier(name="TestCarrier", code="TESTC")
        db.session.add(c)
        db.session.commit()
        db.session.refresh(c)
        yield c


@pytest.fixture()
def sample_order(app, db, sample_customer):
    with app.app_context():
        o = Order(
            order_number="TEST-ORD-001",
            customer_id=sample_customer.id,
            status=OrderStatus.CONFIRMED,
            total_amount=999.0,
            currency="INR",
        )
        db.session.add(o)
        db.session.commit()
        db.session.refresh(o)
        yield o


@pytest.fixture()
def sample_shipment(app, db, sample_order, sample_carrier):
    with app.app_context():
        s = Shipment(
            order_id=sample_order.id,
            carrier_id=sample_carrier.id,
            awb_number="AWBTESTC0001",
            status=ShipmentStatus.BOOKED,
            origin_city="Mumbai",
            destination_city="Delhi",
        )
        db.session.add(s)
        db.session.commit()
        db.session.refresh(s)
        yield s
