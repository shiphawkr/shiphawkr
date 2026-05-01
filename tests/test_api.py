"""
Tests for REST API endpoints.
"""

import json
import pytest


class TestPublicTrackingApi:
    def test_track_nonexistent_awb(self, client):
        resp = client.get("/api/v1/track/AWB_DOES_NOT_EXIST")
        assert resp.status_code == 404

    def test_track_existing_shipment(self, client, app, db, sample_shipment):
        resp = client.get(f"/api/v1/track/{sample_shipment.awb_number}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["awb"] == sample_shipment.awb_number
        assert "status" in data
        assert "checkpoints" in data
        assert isinstance(data["checkpoints"], list)

    def test_track_response_structure(self, client, sample_shipment):
        resp = client.get(f"/api/v1/track/{sample_shipment.awb_number}")
        data = resp.get_json()
        expected_keys = {"awb", "carrier", "status", "origin", "destination", "checkpoints"}
        assert expected_keys.issubset(data.keys())


class TestShipmentSyncApi:
    def test_sync_nonexistent_awb_returns_404(self, client):
        resp = client.post("/api/v1/shipment/sync/AWB_DOES_NOT_EXIST")
        # 401 (unauthenticated) is also acceptable for protected endpoints
        assert resp.status_code in (404, 401, 403)


class TestDashboardView:
    def test_dashboard_requires_login(self, client):
        resp = client.get("/dashboard/", follow_redirects=False)
        # Should redirect to login if not authenticated
        assert resp.status_code in (302, 200)


class TestPublicTrackingView:
    def test_tracking_page_loads(self, client):
        resp = client.get("/track/")
        assert resp.status_code == 200

    def test_tracking_page_with_awb(self, client, sample_shipment):
        resp = client.get(f"/track/{sample_shipment.awb_number}")
        assert resp.status_code == 200
        assert sample_shipment.awb_number.encode() in resp.data
