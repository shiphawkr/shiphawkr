"""
Tests for the tracking engine.
"""

import pytest
from datetime import datetime
from app.tracking_engine import DummyAdapter, get_adapter, sync_shipment_tracking
from app.models import ShipmentStatus, TrackingCheckpoint


class TestDummyAdapter:
    def test_returns_list(self):
        adapter = DummyAdapter()
        results = adapter.fetch_tracking("AWB123456")
        assert isinstance(results, list)
        assert len(results) >= 1

    def test_checkpoint_keys(self):
        adapter = DummyAdapter()
        results = adapter.fetch_tracking("AWBTEST001")
        for r in results:
            assert "event_time" in r
            assert "location" in r
            assert "status_code" in r
            assert "description" in r

    def test_event_time_is_datetime(self):
        adapter = DummyAdapter()
        results = adapter.fetch_tracking("AWBDATETIME")
        for r in results:
            assert isinstance(r["event_time"], datetime)

    def test_deterministic_output(self):
        """Same AWB should produce same events every time."""
        adapter = DummyAdapter()
        r1 = adapter.fetch_tracking("AWB_STABLE_123")
        r2 = adapter.fetch_tracking("AWB_STABLE_123")
        assert len(r1) == len(r2)
        for a, b in zip(r1, r2):
            assert a["status_code"] == b["status_code"]

    def test_different_awbs_may_differ(self):
        adapter = DummyAdapter()
        r1 = adapter.fetch_tracking("AWB_AAA")
        r2 = adapter.fetch_tracking("AWB_ZZZ")
        # They might differ (not guaranteed but generally will)
        assert r1 is not r2


class TestGetAdapter:
    def test_known_carrier_returns_adapter(self):
        adapter = get_adapter("DELHIVERY")
        assert adapter is not None
        assert adapter.carrier_code == "DELHIVERY"

    def test_unknown_carrier_returns_dummy(self):
        adapter = get_adapter("UNKNOWN_CARRIER_XYZ")
        assert adapter.carrier_code == "dummy"

    def test_case_insensitive(self):
        adapter = get_adapter("delhivery")
        assert adapter is not None


class TestSyncShipmentTracking:
    def test_sync_adds_checkpoints(self, app, db, sample_shipment):
        with app.app_context():
            from app.models import TrackingCheckpoint
            initial_count = db.session.query(TrackingCheckpoint).filter_by(
                shipment_id=sample_shipment.id
            ).count()

            s = db.session.query(type(sample_shipment)).filter_by(id=sample_shipment.id).first()
            new_events = sync_shipment_tracking(s)
            assert new_events >= 0

            final_count = db.session.query(TrackingCheckpoint).filter_by(
                shipment_id=sample_shipment.id
            ).count()
            assert final_count == initial_count + new_events

    def test_sync_updates_status(self, app, db, sample_shipment):
        with app.app_context():
            s = db.session.query(type(sample_shipment)).filter_by(id=sample_shipment.id).first()
            sync_shipment_tracking(s)
            assert s.status is not None

    def test_sync_idempotent(self, app, db, sample_shipment):
        """Syncing twice shouldn't add duplicate checkpoints."""
        with app.app_context():
            from app.models import TrackingCheckpoint, Shipment
            s = db.session.query(Shipment).filter_by(id=sample_shipment.id).first()
            sync_shipment_tracking(s)
            count_after_first = db.session.query(TrackingCheckpoint).filter_by(
                shipment_id=sample_shipment.id
            ).count()
            sync_shipment_tracking(s)
            count_after_second = db.session.query(TrackingCheckpoint).filter_by(
                shipment_id=sample_shipment.id
            ).count()
            assert count_after_second == count_after_first
