"""
Tracking Engine
===============
Fetches tracking data from carrier APIs (or the built-in dummy provider).
Add real carrier adapters by subclassing BaseCarrierAdapter.
"""

import random
from datetime import datetime, timedelta
from typing import List, Dict, Any

from flask import current_app


# ── Status progression for dummy provider ────────────────────────────────────

DUMMY_STATUSES = [
    ("BOOKED", "Shipment booked and AWB generated"),
    ("PICKED_UP", "Package picked up from sender"),
    ("IN_TRANSIT", "Package in transit at sorting facility"),
    ("IN_TRANSIT", "Package arrived at destination hub"),
    ("OUT_FOR_DELIVERY", "Package out for delivery"),
    ("DELIVERED", "Package delivered successfully"),
]

CITIES = [
    "Mumbai", "Delhi", "Bangalore", "Chennai", "Hyderabad",
    "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Surat",
]


def _random_city():
    return random.choice(CITIES)


# ── Base adapter ──────────────────────────────────────────────────────────────

class BaseCarrierAdapter:
    """Abstract base for all carrier tracking adapters."""

    carrier_code: str = "base"

    def fetch_tracking(self, awb: str) -> List[Dict[str, Any]]:
        """
        Returns a list of checkpoint dicts:
        [
            {
                "event_time": datetime,
                "location": str,
                "status_code": str,
                "description": str,
            },
            ...
        ]
        """
        raise NotImplementedError


# ── Dummy adapter ─────────────────────────────────────────────────────────────

class DummyAdapter(BaseCarrierAdapter):
    """
    Generates deterministic fake tracking events based on the AWB number.
    Useful for development and testing without hitting real APIs.
    """

    carrier_code = "dummy"

    def fetch_tracking(self, awb: str) -> List[Dict[str, Any]]:
        # Use AWB hash to get a consistent random seed so results are stable
        seed = sum(ord(c) for c in awb)
        rng = random.Random(seed)

        # Use a FIXED reference epoch (not utcnow) so results are deterministic
        # across multiple calls for the same AWB
        base_time = datetime(2024, 1, 1, 0, 0, 0) + timedelta(days=rng.randint(0, 300))
        checkpoints = []
        city = _random_city()

        # Decide how many statuses to simulate (1 to all)
        num_steps = rng.randint(2, len(DUMMY_STATUSES))
        for i, (code, desc) in enumerate(DUMMY_STATUSES[:num_steps]):
            event_time = base_time + timedelta(hours=i * rng.randint(4, 12))
            transit_city = _random_city() if code == "IN_TRANSIT" else city
            checkpoints.append(
                {
                    "event_time": event_time,
                    "location": transit_city,
                    "status_code": code,
                    "description": desc,
                }
            )

        return checkpoints


# ── Delhivery stub ────────────────────────────────────────────────────────────

class DelhiveryAdapter(BaseCarrierAdapter):
    """
    Stub for Delhivery API integration.
    Replace `fetch_tracking` with real API calls when credentials are set.
    """

    carrier_code = "DELHIVERY"

    def fetch_tracking(self, awb: str) -> List[Dict[str, Any]]:
        # TODO: integrate real Delhivery Tracking API
        # api_key = current_app.config["DELHIVERY_API_KEY"]
        # response = requests.get(
        #     f"https://track.delhivery.com/api/v1/packages/json/?waybill={awb}",
        #     headers={"Authorization": f"Token {api_key}"}
        # )
        current_app.logger.warning("DelhiveryAdapter: using dummy data (not configured)")
        return DummyAdapter().fetch_tracking(awb)


# ── BlueDart stub ─────────────────────────────────────────────────────────────

class BlueDartAdapter(BaseCarrierAdapter):
    """Stub for BlueDart tracking API."""

    carrier_code = "BLUEDART"

    def fetch_tracking(self, awb: str) -> List[Dict[str, Any]]:
        current_app.logger.warning("BlueDartAdapter: using dummy data (not configured)")
        return DummyAdapter().fetch_tracking(awb)


# ── DTDC stub ─────────────────────────────────────────────────────────────────

class DTDCAdapter(BaseCarrierAdapter):
    """Stub for DTDC tracking API."""

    carrier_code = "DTDC"

    def fetch_tracking(self, awb: str) -> List[Dict[str, Any]]:
        current_app.logger.warning("DTDCAdapter: using dummy data (not configured)")
        return DummyAdapter().fetch_tracking(awb)


# ── Registry ──────────────────────────────────────────────────────────────────

ADAPTER_REGISTRY: Dict[str, BaseCarrierAdapter] = {
    "dummy": DummyAdapter(),
    "DELHIVERY": DelhiveryAdapter(),
    "BLUEDART": BlueDartAdapter(),
    "DTDC": DTDCAdapter(),
}


def get_adapter(carrier_code: str) -> BaseCarrierAdapter:
    """Return the adapter for a given carrier code (falls back to dummy)."""
    return ADAPTER_REGISTRY.get(carrier_code.upper(), ADAPTER_REGISTRY["dummy"])


# ── Main engine entry point ───────────────────────────────────────────────────

def sync_shipment_tracking(shipment):
    """
    Fetch latest tracking events for a shipment and persist new checkpoints.
    Returns the count of new checkpoints added.
    """
    from app.models import TrackingCheckpoint, ShipmentStatus
    from app import db

    adapter = get_adapter(
        shipment.carrier.code if shipment.carrier else "dummy"
    )

    try:
        raw_events = adapter.fetch_tracking(shipment.awb_number)
    except Exception as exc:
        current_app.logger.error(
            f"Tracking fetch failed for AWB {shipment.awb_number}: {exc}"
        )
        return 0

    # Collect existing event times to avoid duplicates
    existing_times = {
        cp.event_time for cp in shipment.checkpoints
    }

    new_count = 0
    latest_status_code = None

    for event in sorted(raw_events, key=lambda e: e["event_time"]):
        if event["event_time"] in existing_times:
            continue

        cp = TrackingCheckpoint(
            shipment_id=shipment.id,
            event_time=event["event_time"],
            location=event.get("location", ""),
            status_code=event.get("status_code", ""),
            description=event.get("description", ""),
        )
        db.session.add(cp)
        latest_status_code = event.get("status_code")
        new_count += 1

    # Update shipment status based on latest event
    if latest_status_code:
        status_map = {
            "BOOKED": ShipmentStatus.BOOKED,
            "PICKED_UP": ShipmentStatus.PICKED_UP,
            "IN_TRANSIT": ShipmentStatus.IN_TRANSIT,
            "OUT_FOR_DELIVERY": ShipmentStatus.OUT_FOR_DELIVERY,
            "DELIVERED": ShipmentStatus.DELIVERED,
            "EXCEPTION": ShipmentStatus.EXCEPTION,
            "RETURNED": ShipmentStatus.RETURNED,
        }
        new_status = status_map.get(latest_status_code)
        if new_status and shipment.status != new_status:
            shipment.status = new_status
            if new_status == ShipmentStatus.DELIVERED:
                shipment.actual_delivery = datetime.utcnow()

    shipment.last_synced_at = datetime.utcnow()
    db.session.commit()

    return new_count
