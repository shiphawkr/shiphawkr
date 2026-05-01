"""
Background Tasks
================
APScheduler jobs that run periodically inside the Flask app context.
- Tracking sync job: polls all active shipments and fetches fresh tracking data.
- Alert dispatcher: sends notifications for unnotified checkpoints.
"""

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(daemon=True)


def poll_all_shipments(app):
    """
    Periodic job: sync tracking for all non-delivered shipments.
    Runs inside app context.
    """
    with app.app_context():
        from app import db
        from app.models import Shipment, ShipmentStatus
        from app.tracking_engine import sync_shipment_tracking
        from app.notifications import dispatch_alert

        active_statuses = [
            ShipmentStatus.BOOKED,
            ShipmentStatus.PICKED_UP,
            ShipmentStatus.IN_TRANSIT,
            ShipmentStatus.OUT_FOR_DELIVERY,
        ]

        shipments = (
            db.session.query(Shipment)
            .filter(Shipment.status.in_(active_statuses))
            .all()
        )

        logger.info(f"[Scheduler] Syncing {len(shipments)} active shipments...")

        for shipment in shipments:
            try:
                new_events = sync_shipment_tracking(shipment)
                if new_events > 0:
                    logger.info(
                        f"  AWB {shipment.awb_number}: +{new_events} new checkpoint(s)"
                    )
                    # Dispatch alerts for new unnotified checkpoints
                    unnotified = [
                        cp for cp in shipment.checkpoints if not cp.is_notified
                    ]
                    for cp in unnotified:
                        dispatch_alert(shipment, cp)
                        cp.is_notified = True
                    db.session.commit()
            except Exception as exc:
                logger.error(
                    f"  Error syncing AWB {shipment.awb_number}: {exc}"
                )

        logger.info("[Scheduler] Sync complete.")


def start_scheduler(app):
    """
    Register and start all background jobs.
    Called once during app startup.
    """
    interval_minutes = app.config.get("TRACKING_POLL_INTERVAL_MINUTES", 15)

    scheduler.add_job(
        func=poll_all_shipments,
        trigger=IntervalTrigger(minutes=interval_minutes),
        args=[app],
        id="poll_shipments",
        name="Poll all active shipments",
        replace_existing=True,
    )

    if not scheduler.running:
        scheduler.start()
        logger.info(
            f"[Scheduler] Started — polling every {interval_minutes} minute(s)."
        )
