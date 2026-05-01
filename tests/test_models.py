"""
Tests for database models.
"""

import pytest
from datetime import datetime
from app.models import (
    Customer, Order, OrderItem, OrderStatus,
    Carrier, Shipment, ShipmentStatus,
    TrackingCheckpoint, Alert, AlertType, AlertStatus,
)


class TestCustomerModel:
    def test_create_customer(self, app, db, sample_customer):
        with app.app_context():
            c = db.session.query(Customer).filter_by(id=sample_customer.id).first()
            assert c is not None
            assert c.name == "Test Customer"
            assert c.email == "test@shiphawk.local"
            assert c.is_active is True

    def test_customer_repr(self, app, sample_customer):
        with app.app_context():
            assert repr(sample_customer) == "Test Customer"


class TestOrderModel:
    def test_create_order(self, app, db, sample_order, sample_customer):
        with app.app_context():
            o = db.session.query(Order).filter_by(id=sample_order.id).first()
            assert o is not None
            assert o.order_number == "TEST-ORD-001"
            assert o.status == OrderStatus.CONFIRMED
            assert o.customer_id == sample_customer.id

    def test_order_repr(self, app, sample_order):
        with app.app_context():
            assert repr(sample_order) == "TEST-ORD-001"

    def test_order_has_customer(self, app, db, sample_order):
        with app.app_context():
            order = db.session.query(Order).filter_by(id=sample_order.id).first()
            assert order.customer is not None
            assert order.customer.name == "Test Customer"


class TestOrderItemModel:
    def test_create_order_item(self, app, db, sample_order):
        with app.app_context():
            item = OrderItem(
                order_id=sample_order.id,
                product_name="Test Product",
                sku="SKU-TEST",
                quantity=2,
                unit_price=500.0,
                weight_kg=0.5,
            )
            db.session.add(item)
            db.session.commit()
            assert item.id is not None
            assert repr(item) == "Test Product x2"


class TestCarrierModel:
    def test_create_carrier(self, app, db, sample_carrier):
        with app.app_context():
            c = db.session.query(Carrier).filter_by(id=sample_carrier.id).first()
            assert c is not None
            assert c.code == "TESTC"
            assert c.is_active is True

    def test_carrier_repr(self, app, sample_carrier):
        with app.app_context():
            assert repr(sample_carrier) == "TestCarrier"


class TestShipmentModel:
    def test_create_shipment(self, app, db, sample_shipment):
        with app.app_context():
            s = db.session.query(Shipment).filter_by(id=sample_shipment.id).first()
            assert s is not None
            assert s.awb_number == "AWBTESTC0001"
            assert s.status == ShipmentStatus.BOOKED

    def test_shipment_repr(self, app, sample_shipment):
        with app.app_context():
            assert repr(sample_shipment) == "AWBTESTC0001"

    def test_shipment_relationships(self, app, db, sample_shipment):
        with app.app_context():
            s = db.session.query(Shipment).filter_by(id=sample_shipment.id).first()
            assert s.order.order_number == "TEST-ORD-001"
            assert s.carrier.code == "TESTC"

    def test_latest_checkpoint_none_initially(self, app, db, sample_shipment):
        with app.app_context():
            s = db.session.query(Shipment).filter_by(id=sample_shipment.id).first()
            assert s.latest_checkpoint is None


class TestTrackingCheckpointModel:
    def test_create_checkpoint(self, app, db, sample_shipment):
        with app.app_context():
            cp = TrackingCheckpoint(
                shipment_id=sample_shipment.id,
                event_time=datetime.utcnow(),
                location="Mumbai",
                status_code="BOOKED",
                description="Shipment booked",
            )
            db.session.add(cp)
            db.session.commit()
            assert cp.id is not None

    def test_latest_checkpoint_returned(self, app, db, sample_shipment):
        with app.app_context():
            cp = TrackingCheckpoint(
                shipment_id=sample_shipment.id,
                event_time=datetime.utcnow(),
                location="Delhi",
                status_code="IN_TRANSIT",
                description="In transit",
            )
            db.session.add(cp)
            db.session.commit()
            s = db.session.query(Shipment).filter_by(id=sample_shipment.id).first()
            assert s.latest_checkpoint is not None


class TestAlertModel:
    def test_create_alert(self, app, db, sample_shipment):
        with app.app_context():
            a = Alert(
                shipment_id=sample_shipment.id,
                alert_type=AlertType.EMAIL,
                status=AlertStatus.PENDING,
                recipient="customer@example.com",
                subject="Test Alert",
                body="Test body",
            )
            db.session.add(a)
            db.session.commit()
            assert a.id is not None
            assert a.status == AlertStatus.PENDING
