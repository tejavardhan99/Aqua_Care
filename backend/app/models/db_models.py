from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    JSON,
    String,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Reading(Base):
    """
    Periodic and risk-change pond telemetry snapshots stored in PostgreSQL (or SQLite fallback).
    """
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pond_id = Column(String(64), default="pond01", index=True, nullable=False)
    ts = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )

    temperature = Column(Float, nullable=True)
    do = Column(Float, nullable=True)
    ph = Column(Float, nullable=True)
    ammonia = Column(Float, nullable=True)
    nitrate = Column(Float, nullable=True)
    turbidity = Column(Float, nullable=True)
    water_level = Column(Float, nullable=True)

    aerator = Column(Boolean, nullable=True)
    water_pump = Column(Boolean, nullable=True)
    feeder_pump = Column(Boolean, nullable=True)
    dosing_pump = Column(Boolean, nullable=True)
    alarm = Column(Boolean, nullable=True)
    data_ok = Column(Boolean, nullable=True)
    uptime_s = Column(Integer, nullable=True)

    overall_risk = Column(String(32), nullable=True)
    causes = Column(JSON, nullable=True)
    summary_message = Column(String(512), nullable=True)

    __table_args__ = (
        Index("ix_readings_pond_id_ts", "pond_id", "ts"),
    )


class AlertEvent(Base):
    """
    Lifecycle record of critical/warning hazard events (start, escalation peak, resolution).
    Never purged by telemetry retention cleanup.
    """
    __tablename__ = "alert_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pond_id = Column(String(64), default="pond01", index=True, nullable=False)
    rule_id = Column(String(128), index=True, nullable=False)
    severity = Column(String(32), nullable=False)
    peak_severity = Column(String(32), nullable=False)
    parameters_involved = Column(JSON, nullable=False, default=list)
    snapshot = Column(JSON, nullable=False, default=dict)
    peak_snapshot = Column(JSON, nullable=False, default=dict)
    recommended_actions = Column(JSON, nullable=False, default=list)
    message = Column(String(1024), nullable=False)
    started_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Float, nullable=True)

    __table_args__ = (
        Index("ix_alert_events_pond_rule_open", "pond_id", "rule_id", "resolved_at"),
    )
