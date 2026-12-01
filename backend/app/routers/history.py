import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

import app.history as history_store
from app.models.db_models import AlertEvent, Reading

logger = logging.getLogger("aquacare.history.router")

router = APIRouter(prefix="/api/history", tags=["History"])


def _round_opt(val: Any, digits: int = 2) -> Optional[float]:
    if val is None:
        return None
    return round(float(val), digits)


def _format_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return history_store.ensure_utc(dt).isoformat()


def _format_bucket_iso(bucket: Any) -> str:
    if isinstance(bucket, datetime):
        return history_store.ensure_utc(bucket).isoformat()
    if isinstance(bucket, str):
        # SQLite strftime returns 'YYYY-MM-DD HH:00:00' or ISO string
        try:
            parsed = datetime.fromisoformat(bucket.replace(" ", "T"))
            return history_store.ensure_utc(parsed).isoformat()
        except ValueError:
            return bucket
    return str(bucket)


@router.get("/readings", response_model=List[Dict[str, Any]])
def get_readings_history(
    pond_id: str = Query("pond01"),
    hours: int = Query(24, ge=1, le=720),
    db: Session = Depends(history_store.get_db),
):
    """
    Returns persisted sensor readings for a pond within the requested lookback window (max 720h / 30d).
    """
    norm_pond = history_store.normalize_pond_id(pond_id)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    try:
        rows = (
            db.query(Reading)
            .filter(Reading.pond_id == norm_pond, Reading.ts >= cutoff)
            .order_by(Reading.ts.asc())
            .all()
        )
        return [
            {
                "id": r.id,
                "pond_id": r.pond_id,
                "ts": _format_iso(r.ts),
                "temperature": r.temperature,
                "do": r.do,
                "ph": r.ph,
                "ammonia": r.ammonia,
                "nitrate": r.nitrate,
                "turbidity": r.turbidity,
                "water_level": r.water_level,
                "aerator": r.aerator,
                "water_pump": r.water_pump,
                "feeder_pump": r.feeder_pump,
                "dosing_pump": r.dosing_pump,
                "alarm": r.alarm,
                "data_ok": r.data_ok,
                "uptime_s": r.uptime_s,
                "overall_risk": r.overall_risk,
                "causes": r.causes or [],
                "summary_message": r.summary_message,
            }
            for r in rows
        ]
    except Exception as exc:
        logger.error(f"Failed querying /api/history/readings: {exc}", exc_info=True)
        raise HTTPException(status_code=503, detail="Database unavailable while querying readings history.")


@router.get("/alerts", response_model=List[Dict[str, Any]])
def get_alerts_history(
    pond_id: str = Query("pond01"),
    days: int = Query(7, ge=1, le=365),
    db: Session = Depends(history_store.get_db),
):
    """
    Returns persisted alert events (newest first), including start time, end time, and duration.
    """
    norm_pond = history_store.normalize_pond_id(pond_id)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    try:
        rows = (
            db.query(AlertEvent)
            .filter(AlertEvent.pond_id == norm_pond, AlertEvent.started_at >= cutoff)
            .order_by(AlertEvent.started_at.desc())
            .all()
        )
        return [
            {
                "id": ev.id,
                "pond_id": ev.pond_id,
                "rule_id": ev.rule_id,
                "severity": ev.severity,
                "peak_severity": ev.peak_severity,
                "parameters_involved": ev.parameters_involved or [],
                "snapshot": ev.snapshot or {},
                "peak_snapshot": ev.peak_snapshot or {},
                "recommended_actions": ev.recommended_actions or [],
                "message": ev.message,
                "started_at": _format_iso(ev.started_at),
                "resolved_at": _format_iso(ev.resolved_at),
                "duration_seconds": ev.duration_seconds,
            }
            for ev in rows
        ]
    except Exception as exc:
        logger.error(f"Failed querying /api/history/alerts: {exc}", exc_info=True)
        raise HTTPException(status_code=503, detail="Database unavailable while querying alert history.")


@router.get("/alerts/summary", response_model=Dict[str, Any])
def get_alerts_summary(
    days: int = Query(30, ge=1, le=365),
    pond_id: Optional[str] = Query(None),
    db: Session = Depends(history_store.get_db),
):
    """
    Aggregates alert counts per rule_id, per parameter, and total CRITICAL duration across the window.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    now_utc = datetime.now(timezone.utc)
    try:
        query = db.query(AlertEvent).filter(AlertEvent.started_at >= cutoff)
        if pond_id:
            query = query.filter(AlertEvent.pond_id == history_store.normalize_pond_id(pond_id))
        rows = query.all()

        by_rule_id: Dict[str, int] = {}
        by_parameter: Dict[str, int] = {}
        open_events = 0
        total_critical_seconds = 0.0

        for ev in rows:
            by_rule_id[ev.rule_id] = by_rule_id.get(ev.rule_id, 0) + 1
            for param in (ev.parameters_involved or []):
                by_parameter[param] = by_parameter.get(param, 0) + 1

            if ev.resolved_at is None:
                open_events += 1

            if ev.peak_severity == "CRITICAL" or ev.severity == "CRITICAL":
                if ev.duration_seconds is not None:
                    total_critical_seconds += float(ev.duration_seconds)
                else:
                    start_ts = history_store.ensure_utc(ev.started_at) or now_utc
                    total_critical_seconds += max(0.0, (now_utc - start_ts).total_seconds())

        return {
            "days": days,
            "total_events": len(rows),
            "open_events": open_events,
            "by_rule_id": by_rule_id,
            "by_parameter": by_parameter,
            "total_critical_seconds": round(total_critical_seconds, 2),
        }
    except Exception as exc:
        logger.error(f"Failed querying /api/history/alerts/summary: {exc}", exc_info=True)
        raise HTTPException(status_code=503, detail="Database unavailable while querying alert summary.")


@router.get("/hourly", response_model=List[Dict[str, Any]])
def get_hourly_averages(
    days: int = Query(30, ge=1, le=365),
    pond_id: str = Query("pond01"),
    db: Session = Depends(history_store.get_db),
):
    """
    Returns hourly averaged sensor telemetry over the requested day window.
    Uses PostgreSQL date_trunc when connected to Postgres, and SQLite strftime fallback locally.
    """
    norm_pond = history_store.normalize_pond_id(pond_id)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    try:
        dialect_name = history_store.engine.dialect.name
        if dialect_name == "postgresql":
            bucket_expr = func.date_trunc("hour", Reading.ts)
        else:
            bucket_expr = func.strftime("%Y-%m-%dT%H:00:00+00:00", Reading.ts)

        rows = (
            db.query(
                bucket_expr.label("hour_bucket"),
                func.avg(Reading.temperature).label("temperature"),
                func.avg(Reading.do).label("do"),
                func.avg(Reading.ph).label("ph"),
                func.avg(Reading.ammonia).label("ammonia"),
                func.avg(Reading.nitrate).label("nitrate"),
                func.avg(Reading.turbidity).label("turbidity"),
                func.avg(Reading.water_level).label("water_level"),
                func.count(Reading.id).label("reading_count"),
            )
            .filter(Reading.pond_id == norm_pond, Reading.ts >= cutoff)
            .group_by(bucket_expr)
            .order_by(bucket_expr.asc())
            .all()
        )

        return [
            {
                "hour": _format_bucket_iso(r.hour_bucket),
                "temperature": _round_opt(r.temperature, 2),
                "do": _round_opt(r.do, 2),
                "ph": _round_opt(r.ph, 2),
                "ammonia": _round_opt(r.ammonia, 3),
                "nitrate": _round_opt(r.nitrate, 2),
                "turbidity": _round_opt(r.turbidity, 1),
                "water_level": _round_opt(r.water_level, 2),
                "reading_count": int(r.reading_count or 0),
            }
            for r in rows
        ]
    except Exception as exc:
        logger.error(f"Failed querying /api/history/hourly: {exc}", exc_info=True)
        raise HTTPException(status_code=503, detail="Database unavailable while querying hourly aggregates.")
