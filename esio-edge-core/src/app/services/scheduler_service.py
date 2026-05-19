"""
SchedulerService — manages APScheduler jobs for scan and report cycles.
Reacts to SCHEDULE_UPDATED to add/replace jobs for a source.
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.events import EventBus, SCHEDULE_UPDATED, SCAN_REQUESTED, REPORT_REQUESTED
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

RETENTION_SWEEP_JOB_ID = "historian_retention_sweep"


class SchedulerService:
    def __init__(self, event_bus: EventBus, scheduler: AsyncIOScheduler):
        self._event_bus = event_bus
        self._scheduler = scheduler
        event_bus.subscribe(SCHEDULE_UPDATED, self._on_schedule_updated)

    async def _on_schedule_updated(self, payload: dict) -> None:
        source_id = payload.get("source_id")
        source_name = payload.get("source_name")
        scan_rate_ms = payload.get("scan_rate")    # milliseconds
        report_rate_ms = payload.get("report_rate")
        enabled = payload.get("enabled", True)

        if not source_name:
            return

        scan_job_id = f"scan_{source_name}"
        report_job_id = f"report_{source_name}"

        # Remove existing jobs
        for job_id in (scan_job_id, report_job_id):
            if self._scheduler.get_job(job_id):
                self._scheduler.remove_job(job_id)

        if not enabled:
            log.info("SchedulerService removed jobs for disabled source", source=source_name)
            return

        # Scan job
        if scan_rate_ms:
            scan_seconds = max(1, scan_rate_ms // 1000)
            self._scheduler.add_job(
                self._fire_scan,
                "interval",
                seconds=scan_seconds,
                id=scan_job_id,
                kwargs={"source_name": source_name},
                replace_existing=True,
            )
            log.info("SchedulerService scan job set", source=source_name, seconds=scan_seconds)

        # Report job
        if report_rate_ms:
            report_seconds = max(1, report_rate_ms // 1000)
            self._scheduler.add_job(
                self._fire_report,
                "interval",
                seconds=report_seconds,
                id=report_job_id,
                kwargs={"source_name": source_name, "source_id": source_id},
                replace_existing=True,
            )
            log.info("SchedulerService report job set", source=source_name, seconds=report_seconds)

    async def _fire_scan(self, source_name: str) -> None:
        await self._event_bus.publish(SCAN_REQUESTED, {"source_name": source_name})

    async def _fire_report(self, source_name: str, source_id: str) -> None:
        await self._event_bus.publish(REPORT_REQUESTED, {"source_name": source_name, "source_id": source_id, "tags": []})

    def add_retention_sweep(self, sweep_fn) -> None:
        self._scheduler.add_job(
            sweep_fn, "interval", hours=24, id=RETENTION_SWEEP_JOB_ID, replace_existing=True
        )
        log.info("SchedulerService retention sweep job registered")
