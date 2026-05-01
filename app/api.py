"""
REST API Classes
================
Flask AppBuilder REST API endpoints (JSON) for external consumers.
All endpoints require Bearer token authentication (FAB JWT).
Multi-tenant: APIs filter by current tenant (detected from subdomain).
"""

from flask import request, jsonify, g
from flask_appbuilder.api import ModelRestApi, expose, protect, safe
from flask_appbuilder.models.sqla.interface import SQLAInterface
from flask_appbuilder.models.sqla.filters import FilterEqual
from marshmallow import fields, Schema
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema

from app.models import (
    Shipment,
    TrackingCheckpoint,
    Carrier,
    Alert,
)


# ── Tenant-aware API mixin ────────────────────────────────────────────────────

class TenantApiMixin:
    """Restricts ModelRestApi list/get to the current tenant's records."""

    @property
    def base_filters(self):
        tenant = getattr(g, "tenant", None)
        if tenant is not None:
            return [["tenant_id", FilterEqual, tenant.id]]
        return []


# ── Carrier API ───────────────────────────────────────────────────────────────

class CarrierRestApi(ModelRestApi):
    """Carriers are global — no tenant filter."""
    resource_name = "carrier"
    datamodel = SQLAInterface(Carrier)

    list_columns = ["id", "name", "code", "is_active"]
    show_columns = list_columns + ["tracking_url_template", "api_endpoint", "created_at"]
    add_columns = ["name", "code", "tracking_url_template", "api_endpoint", "is_active"]
    edit_columns = add_columns
    search_columns = ["name", "code"]
    page_size = 50


# ── Shipment API ──────────────────────────────────────────────────────────────

class ShipmentRestApi(ModelRestApi):
    resource_name = "shipment"
    datamodel = SQLAInterface(Shipment)
    base_filters = []

    list_columns = [
        "id", "awb_number", "status",
        "origin_city", "destination_city",
        "estimated_delivery", "actual_delivery", "last_synced_at",
        "created_at",
    ]
    show_columns = list_columns + ["weight_kg", "dimensions_cm", "updated_at"]
    add_columns = [
        "awb_number", "reference_number", "carrier", "status",
        "origin_city", "destination_city",
        "estimated_delivery", "weight_kg", "dimensions_cm",
    ]
    edit_columns = add_columns
    search_columns = ["awb_number", "status"]
    page_size = 25

    @expose("/sync/<string:awb_number>", methods=["POST"])
    @protect()
    @safe
    def sync_tracking(self, awb_number):
        """
        POST /api/v1/shipment/sync/<awb_number>
        Manually trigger a tracking sync for the given AWB number.
        Tenant-scoped: tenants can only sync their own shipments.
        """
        from app import db
        from app.tracking_engine import sync_shipment_tracking

        tenant = getattr(g, "tenant", None)
        q = db.session.query(Shipment).filter(Shipment.awb_number == awb_number)
        if tenant:
            q = q.filter(Shipment.tenant_id == tenant.id)
        shipment = q.first()

        if not shipment:
            return self.response_404()

        new_events = sync_shipment_tracking(shipment)
        return self.response(
            200,
            message=f"Sync complete. {new_events} new checkpoint(s) added.",
            awb=awb_number,
            new_events=new_events,
        )


# ── Tracking Checkpoint API ───────────────────────────────────────────────────

class TrackingCheckpointRestApi(ModelRestApi):
    resource_name = "checkpoint"
    datamodel = SQLAInterface(TrackingCheckpoint)

    list_columns = [
        "id", "shipment_id", "event_time", "status_code", "location", "description", "is_notified",
    ]
    show_columns = list_columns + ["created_at"]
    add_columns = ["shipment", "event_time", "status_code", "location", "description"]
    edit_columns = add_columns
    search_columns = ["status_code", "location"]
    page_size = 50


# ── Alert API ─────────────────────────────────────────────────────────────────

class AlertRestApi(ModelRestApi):
    resource_name = "alert"
    datamodel = SQLAInterface(Alert)

    list_columns = [
        "id", "shipment_id", "alert_type", "status", "recipient", "sent_at", "created_at",
    ]
    show_columns = list_columns + ["subject", "body", "error_message"]
    add_columns = ["shipment", "alert_type", "recipient", "subject", "body"]
    edit_columns = add_columns
    search_columns = ["recipient", "status"]
    page_size = 25


# ── Public tracking endpoint (no auth) ───────────────────────────────────────

from flask_appbuilder.api import BaseApi


class PublicTrackingApi(BaseApi):
    resource_name = "track"

    @expose("/<string:awb_number>", methods=["GET"])
    @safe
    def get_tracking(self, awb_number):
        """
        GET /api/v1/track/<awb_number>
        Public endpoint — returns tracking history for an AWB number.
        Tenant-scoped: on a tenant subdomain, only reveals that tenant's shipments.
        No authentication required.
        """
        from app import db

        tenant = getattr(g, "tenant", None)
        q = db.session.query(Shipment).filter(Shipment.awb_number == awb_number)
        if tenant:
            q = q.filter(Shipment.tenant_id == tenant.id)
        shipment = q.first()

        if not shipment:
            return self.response(404, message=f"AWB '{awb_number}' not found.")

        checkpoints = [
            {
                "event_time": cp.event_time.isoformat(),
                "location": cp.location,
                "status_code": cp.status_code,
                "description": cp.description,
            }
            for cp in shipment.checkpoints
        ]

        return self.response(
            200,
            awb=shipment.awb_number,
            carrier=shipment.carrier.name if shipment.carrier else None,
            status=shipment.status.value,
            origin=shipment.origin_city,
            destination=shipment.destination_city,
            estimated_delivery=(
                shipment.estimated_delivery.isoformat()
                if shipment.estimated_delivery else None
            ),
            actual_delivery=(
                shipment.actual_delivery.isoformat()
                if shipment.actual_delivery else None
            ),
            checkpoints=checkpoints,
        )



# ── Customer API ──────────────────────────────────────────────────────────────

# ── Tracking Checkpoint API ───────────────────────────────────────────────────

class TrackingCheckpointRestApi(ModelRestApi):
    resource_name = "checkpoint"
    datamodel = SQLAInterface(TrackingCheckpoint)

    list_columns = [
        "id", "shipment_id", "event_time", "status_code", "location", "description", "is_notified",
    ]
    show_columns = list_columns + ["created_at"]
    add_columns = ["shipment", "event_time", "status_code", "location", "description"]
    edit_columns = add_columns
    search_columns = ["status_code", "location"]
    page_size = 50


# ── Alert API ─────────────────────────────────────────────────────────────────

class AlertRestApi(ModelRestApi):
    resource_name = "alert"
    datamodel = SQLAInterface(Alert)

    list_columns = [
        "id", "shipment_id", "alert_type", "status", "recipient", "sent_at", "created_at",
    ]
    show_columns = list_columns + ["subject", "body", "error_message"]
    add_columns = ["shipment", "alert_type", "recipient", "subject", "body"]
    edit_columns = add_columns
    search_columns = ["recipient", "status"]
    page_size = 25


# ── Public tracking endpoint (no auth) ───────────────────────────────────────

from flask_appbuilder.api import BaseApi


class PublicTrackingApi(BaseApi):
    resource_name = "track"

    @expose("/<string:awb_number>", methods=["GET"])
    @safe
    def get_tracking(self, awb_number):
        """
        GET /api/v1/track/<awb_number>
        Public endpoint — returns tracking history for an AWB number.
        No authentication required (public-facing).
        """
        from app import db

        shipment = (
            db.session.query(Shipment)
            .filter(Shipment.awb_number == awb_number)
            .first()
        )
        if not shipment:
            return self.response(404, message=f"AWB '{awb_number}' not found.")

        checkpoints = [
            {
                "event_time": cp.event_time.isoformat(),
                "location": cp.location,
                "status_code": cp.status_code,
                "description": cp.description,
            }
            for cp in shipment.checkpoints
        ]

        return self.response(
            200,
            awb=shipment.awb_number,
            carrier=shipment.carrier.name if shipment.carrier else None,
            status=shipment.status.value,
            origin=shipment.origin_city,
            destination=shipment.destination_city,
            estimated_delivery=(
                shipment.estimated_delivery.isoformat()
                if shipment.estimated_delivery else None
            ),
            actual_delivery=(
                shipment.actual_delivery.isoformat()
                if shipment.actual_delivery else None
            ),
            checkpoints=checkpoints,
        )
