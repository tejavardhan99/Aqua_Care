import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.models.db_models import AlertEvent, Base, Reading

logger = logging.getLogger("aquacare.history")

READING_THROTTLE_SECONDS = 60

SEVERITY_RANK: Dict[str, int] = {
    "INFO": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "WARNING": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


def _resolve_database_url(override_url: Optional[str] = None) -> str:
    url = (override_url if override_url is not None else os.getenv("DATABASE_URL", "")).strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if not url:
        url = "sqlite:///./aquacare.db"
    return url


def _build_engine(database_url: str):
    kwargs: Dict[str, Any] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(database_url, **kwargs)


DATABASE_URL = _resolve_database_url()
engine = _build_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Single-worker thread pool ensures DB writes never block MQTT or asyncio loops
# and preserves chronological ordering for open/resolve alert lifecycle updates.
_db_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aquacare-db")

# Per-pond throttle state: pond_id -> (last_saved_ts_utc, last_overall_risk)
_throttle_lock = threading.Lock()
_last_saved_by_pond: Dict[str, Tuple[datetime, str]] = {}


def configure_database(database_url: Optional[str] = None) -> None:
    """
    Reconfigures the SQLAlchemy engine and session factory (used primarily in tests).
    """
    global DATABASE_URL, engine, SessionLocal
    try:
        engine.dispose()
    except Exception:
        pass
    DATABASE_URL = _resolve_database_url(database_url)
    engine = _build_engine(DATABASE_URL)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    reset_throttle_state()


def reset_throttle_state() -> None:
    with _throttle_lock:
        _last_saved_by_pond.clear()


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def normalize_pond_id(pond_id: Optional[str]) -> str:
    if not pond_id:
        return "pond01"
    cleaned = pond_id.strip()
    lowered = cleaned.lower()
    if lowered.startswith("esp32-"):
        lowered = lowered[len("esp32-"):]
    if lowered in ("pond-01", "pond_01", "pond01"):
        return "pond01"
    if lowered in ("pond-02", "pond_02", "pond02"):
        return "pond02"
    return lowered


def extract_parameters_involved(parameter: str) -> List[str]:
    if parameter == "compound:temp_do":
        return ["temperature", "dissolved_oxygen"]
    if parameter == "compound:nh3_ph":
        return ["ammonia", "ph"]
    return [parameter] if parameter else []


def _get_field(obj: Any, *keys: str, default: Any = None) -> Any:
    for key in keys:
        if isinstance(obj, dict):
            if key in obj and obj[key] is not None:
                return obj[key]
        elif hasattr(obj, key):
            val = getattr(obj, key)
            if val is not None:
                return val
    return default


def _float_or_none(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _bool_or_none(val: Any) -> Optional[bool]:
    if val is None:
        return None
    return bool(val)


def _int_or_none(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def build_snapshot(data: Any) -> Dict[str, Any]:
    """
    Normalizes a raw MQTT dict or TelemetryRecord into a JSON-serializable sensor snapshot.
    """
    flags = _get_field(data, "device_flags")
    return {
        "temperature": _float_or_none(_get_field(data, "temperature")),
        "do": _float_or_none(_get_field(data, "do", "dissolved_oxygen")),
        "ph": _float_or_none(_get_field(data, "ph")),
        "ammonia": _float_or_none(_get_field(data, "ammonia")),
        "nitrate": _float_or_none(_get_field(data, "nitrate")),
        "turbidity": _float_or_none(_get_field(data, "turbidity")),
        "water_level": _float_or_none(_get_field(data, "water_level")),
        "aerator": _bool_or_none(
            _get_field(data, "aerator")
            if _get_field(data, "aerator") is not None
            else _get_field(flags, "aerator_relay")
        ),
        "water_pump": _bool_or_none(
            _get_field(data, "water_pump")
            if _get_field(data, "water_pump") is not None
            else _get_field(flags, "pump_relay")
        ),
        "feeder_pump": _bool_or_none(
            _get_field(data, "feeder_pump")
            if _get_field(data, "feeder_pump") is not None
            else _get_field(flags, "feeder_relay")
        ),
        "dosing_pump": _bool_or_none(
            _get_field(data, "dosing_pump")
            if _get_field(data, "dosing_pump") is not None
            else _get_field(flags, "dosing_relay")
        ),
        "alarm": _bool_or_none(
            _get_field(data, "alarm")
            if _get_field(data, "alarm") is not None
            else _get_field(flags, "alarm_active")
        ),
        "data_ok": _bool_or_none(
            _get_field(data, "data_ok")
            if _get_field(data, "data_ok") is not None
            else _get_field(flags, "data_ok")
        ),
        "uptime_s": _int_or_none(
            _get_field(data, "uptime_s")
            if _get_field(data, "uptime_s") is not None
            else _get_field(flags, "uptime_seconds")
        ),
    }


def init_db() -> bool:
    """
    Creates database tables automatically on startup.
    Wrapped in try/except so live telemetry continues even if DB is temporarily unreachable.
    """
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables initialized successfully.")
        return True
    except Exception as exc:
        logger.error(f"Failed to initialize database tables: {exc}", exc_info=True)
        return False


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _serialize_causes(evaluation: Any) -> List[Dict[str, Any]]:
    causes = _get_field(evaluation, "causes", default=[]) or []
    serialized: List[Dict[str, Any]] = []
    for c in causes:
        if isinstance(c, dict):
            serialized.append(c)
        elif hasattr(c, "model_dump"):
            serialized.append(c.model_dump())
        elif hasattr(c, "dict"):
            serialized.append(c.dict())
    return serialized


def save_reading(
    pond_id: str,
    data: Any,
    evaluation: Any,
    now: Optional[datetime] = None,
) -> bool:
    """
    Persists a telemetry reading at most once every 60 seconds per pond,
    OR immediately whenever overall_risk changes.
    Returns True if a row was written, False if throttled or on error.
    """
    norm_pond = normalize_pond_id(pond_id)
    ts = ensure_utc(now or datetime.now(timezone.utc))
    overall_risk = str(_get_field(evaluation, "overall_risk", default="LOW"))

    with _throttle_lock:
        prev = _last_saved_by_pond.get(norm_pond)
        if prev is not None:
            prev_ts, prev_risk = prev
            elapsed = (ts - prev_ts).total_seconds()
            if overall_risk == prev_risk and elapsed < READING_THROTTLE_SECONDS:
                return False

    snap = build_snapshot(data)
    causes_json = _serialize_causes(evaluation)
    summary_message = _get_field(evaluation, "summary_message", default="")

    db = SessionLocal()
    try:
        row = Reading(
            pond_id=norm_pond,
            ts=ts,
            temperature=snap["temperature"],
            do=snap["do"],
            ph=snap["ph"],
            ammonia=snap["ammonia"],
            nitrate=snap["nitrate"],
            turbidity=snap["turbidity"],
            water_level=snap["water_level"],
            aerator=snap["aerator"],
            water_pump=snap["water_pump"],
            feeder_pump=snap["feeder_pump"],
            dosing_pump=snap["dosing_pump"],
            alarm=snap["alarm"],
            data_ok=snap["data_ok"],
            uptime_s=snap["uptime_s"],
            overall_risk=overall_risk,
            causes=causes_json,
            summary_message=summary_message,
        )
        db.add(row)
        db.commit()
        with _throttle_lock:
            _last_saved_by_pond[norm_pond] = (ts, overall_risk)
        return True
    except Exception as exc:
        db.rollback()
        logger.error(f"DB error in save_reading({norm_pond}): {exc}", exc_info=True)
        return False
    finally:
        db.close()


def open_alert(
    pond_id: str,
    rule_id: str,
    severity: str,
    parameters_involved: List[str],
    snapshot: Dict[str, Any],
    recommended_actions: List[Any],
    message: str,
    started_at: Optional[datetime] = None,
) -> Optional[int]:
    """
    Opens a new AlertEvent when a condition triggers, or updates peak_severity and
    peak_snapshot on an existing open event (resolved_at IS NULL) for (pond_id, rule_id).
    """
    norm_pond = normalize_pond_id(pond_id)
    ts = ensure_utc(started_at or datetime.now(timezone.utc))

    db = SessionLocal()
    try:
        existing = (
            db.query(AlertEvent)
            .filter(
                AlertEvent.pond_id == norm_pond,
                AlertEvent.rule_id == rule_id,
                AlertEvent.resolved_at.is_(None),
            )
            .order_by(AlertEvent.started_at.desc())
            .first()
        )

        if existing is not None:
            existing.severity = severity
            if SEVERITY_RANK.get(severity, 0) >= SEVERITY_RANK.get(existing.peak_severity, 0):
                existing.peak_severity = severity
                existing.peak_snapshot = snapshot or {}
            if recommended_actions:
                existing.recommended_actions = recommended_actions
            if message:
                existing.message = message
            db.commit()
            return existing.id

        row = AlertEvent(
            pond_id=norm_pond,
            rule_id=rule_id,
            severity=severity,
            peak_severity=severity,
            parameters_involved=parameters_involved or [],
            snapshot=snapshot or {},
            peak_snapshot=snapshot or {},
            recommended_actions=recommended_actions or [],
            message=message or rule_id,
            started_at=ts,
            resolved_at=None,
            duration_seconds=None,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id
    except Exception as exc:
        db.rollback()
        logger.error(f"DB error in open_alert({norm_pond}, {rule_id}): {exc}", exc_info=True)
        return None
    finally:
        db.close()


def resolve_alert(
    pond_id: str,
    rule_id: str,
    resolved_at: Optional[datetime] = None,
) -> int:
    """
    Closes any open AlertEvent for (pond_id, rule_id), filling resolved_at and duration_seconds.
    """
    norm_pond = normalize_pond_id(pond_id)
    end_ts = ensure_utc(resolved_at or datetime.now(timezone.utc))

    db = SessionLocal()
    try:
        open_events = (
            db.query(AlertEvent)
            .filter(
                AlertEvent.pond_id == norm_pond,
                AlertEvent.rule_id == rule_id,
                AlertEvent.resolved_at.is_(None),
            )
            .all()
        )
        if not open_events:
            return 0

        for ev in open_events:
            start_ts = ensure_utc(ev.started_at) or end_ts
            ev.resolved_at = end_ts
            ev.duration_seconds = round(max(0.0, (end_ts - start_ts).total_seconds()), 2)

        db.commit()
        return len(open_events)
    except Exception as exc:
        db.rollback()
        logger.error(f"DB error in resolve_alert({norm_pond}, {rule_id}): {exc}", exc_info=True)
        return 0
    finally:
        db.close()


def cleanup_old_readings(days: int = 90) -> int:
    """
    Retention job: deletes telemetry readings older than `days` days.
    Never deletes alert_events.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    db = SessionLocal()
    try:
        deleted = (
            db.query(Reading)
            .filter(Reading.ts < cutoff)
            .delete(synchronize_session=False)
        )
        db.commit()
        logger.info(f"Retention cleanup removed {deleted} readings older than {days} days.")
        return int(deleted or 0)
    except Exception as exc:
        db.rollback()
        logger.error(f"DB error in cleanup_old_readings: {exc}", exc_info=True)
        return 0
    finally:
        db.close()


def submit_save_reading(
    pond_id: str,
    data: Any,
    evaluation: Any,
    now: Optional[datetime] = None,
) -> None:
    try:
        _db_executor.submit(save_reading, pond_id, data, evaluation, now)
    except Exception as exc:
        logger.error(f"Failed to submit save_reading task: {exc}")


def submit_open_alert(
    pond_id: str,
    rule_id: str,
    severity: str,
    parameters_involved: List[str],
    snapshot: Dict[str, Any],
    recommended_actions: List[Any],
    message: str,
    started_at: Optional[datetime] = None,
) -> None:
    try:
        _db_executor.submit(
            open_alert,
            pond_id,
            rule_id,
            severity,
            parameters_involved,
            snapshot,
            recommended_actions,
            message,
            started_at,
        )
    except Exception as exc:
        logger.error(f"Failed to submit open_alert task: {exc}")


def submit_resolve_alert(
    pond_id: str,
    rule_id: str,
    resolved_at: Optional[datetime] = None,
) -> None:
    try:
        _db_executor.submit(resolve_alert, pond_id, rule_id, resolved_at)
    except Exception as exc:
        logger.error(f"Failed to submit resolve_alert task: {exc}")
