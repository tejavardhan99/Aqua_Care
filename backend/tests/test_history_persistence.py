from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

import app.history as history_store
from app.engine.rule_engine import evaluate_readings
from app.main import app
from app.models.db_models import AlertEvent, Reading


def _setup_temp_db(tmp_path):
    db_file = tmp_path / "test_aquacare.db"
    history_store.configure_database(f"sqlite:///{db_file.as_posix()}")
    assert history_store.init_db() is True


def test_save_reading_throttling_and_risk_change(tmp_path):
    _setup_temp_db(tmp_path)
    t0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)

    safe_eval = evaluate_readings(
        temperature=29.0,
        ph=7.6,
        dissolved_oxygen=6.2,
        turbidity=35.0,
        ammonia=0.04,
        water_level=1.35,
    )
    crit_eval = evaluate_readings(
        temperature=33.0,
        ph=7.6,
        dissolved_oxygen=2.4,
        turbidity=35.0,
        ammonia=0.04,
        water_level=1.35,
    )

    payload_safe = {
        "temperature": 29.0,
        "do": 6.2,
        "ammonia": 0.04,
        "turbidity": 35.0,
        "nitrate": 3.5,
        "aerator": 0,
        "data_ok": 1,
        "uptime_s": 100,
    }
    payload_crit = {
        "temperature": 33.0,
        "do": 2.4,
        "ammonia": 0.04,
        "turbidity": 35.0,
        "nitrate": 3.5,
        "aerator": 1,
        "alarm": 1,
        "data_ok": 1,
        "uptime_s": 115,
    }

    # 1. First reading always saves
    assert history_store.save_reading("pond01", payload_safe, safe_eval, now=t0) is True
    # 2. Reading 15s later with same LOW risk is throttled
    assert history_store.save_reading("pond01", payload_safe, safe_eval, now=t0 + timedelta(seconds=15)) is False
    # 3. Reading 20s later with CHANGED risk (LOW -> CRITICAL) saves immediately
    assert history_store.save_reading("pond01", payload_crit, crit_eval, now=t0 + timedelta(seconds=20)) is True
    # 4. Reading 30s after that with same CRITICAL risk is throttled
    assert history_store.save_reading("pond01", payload_crit, crit_eval, now=t0 + timedelta(seconds=50)) is False
    # 5. Reading >=60s later saves normally
    assert history_store.save_reading("pond01", payload_crit, crit_eval, now=t0 + timedelta(seconds=81)) is True

    db = history_store.SessionLocal()
    try:
        rows = db.query(Reading).order_by(Reading.ts.asc()).all()
        assert len(rows) == 3
        assert rows[0].overall_risk == "LOW"
        assert rows[1].overall_risk == "CRITICAL"
        assert rows[1].do == 2.4
        assert rows[1].aerator is True
        assert rows[2].uptime_s == 115
    finally:
        db.close()


def test_open_escalate_and_resolve_alert_lifecycle(tmp_path):
    _setup_temp_db(tmp_path)
    t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)

    initial_snap = {"temperature": 31.5, "do": 3.8, "ammonia": 0.05}
    escalated_snap = {"temperature": 33.2, "do": 2.3, "ammonia": 0.05}

    # Open alert at MEDIUM/HIGH
    event_id = history_store.open_alert(
        pond_id="pond-01",
        rule_id="RULE_COMPOUND_HEAT_HYPOXIA",
        severity="HIGH",
        parameters_involved=["temperature", "dissolved_oxygen"],
        snapshot=initial_snap,
        recommended_actions=[{"action_id": "ACT_AERATOR_ON", "title": "Turn ON Aerator"}],
        message="High temp and dropping oxygen.",
        started_at=t0,
    )
    assert event_id is not None

    # Escalate the same open condition -> must update existing row, not duplicate
    escalated_id = history_store.open_alert(
        pond_id="pond01",
        rule_id="RULE_COMPOUND_HEAT_HYPOXIA",
        severity="CRITICAL",
        parameters_involved=["temperature", "dissolved_oxygen"],
        snapshot=escalated_snap,
        recommended_actions=[{"action_id": "ACT_AERATOR_EMERGENCY", "title": "Emergency Aerators"}],
        message="Severe heat-induced hypoxia.",
        started_at=t0 + timedelta(seconds=45),
    )
    assert escalated_id == event_id

    db = history_store.SessionLocal()
    try:
        open_rows = db.query(AlertEvent).all()
        assert len(open_rows) == 1
        assert open_rows[0].severity == "CRITICAL"
        assert open_rows[0].peak_severity == "CRITICAL"
        assert open_rows[0].snapshot == initial_snap
        assert open_rows[0].peak_snapshot == escalated_snap
        assert open_rows[0].resolved_at is None
    finally:
        db.close()

    # Resolve after 180 seconds
    resolved_count = history_store.resolve_alert(
        pond_id="pond-01",
        rule_id="RULE_COMPOUND_HEAT_HYPOXIA",
        resolved_at=t0 + timedelta(seconds=180),
    )
    assert resolved_count == 1

    db = history_store.SessionLocal()
    try:
        ev = db.query(AlertEvent).filter(AlertEvent.id == event_id).first()
        assert ev is not None
        assert ev.resolved_at is not None
        assert ev.duration_seconds == 180.0
    finally:
        db.close()

    # Re-opening after resolution creates a distinct second row
    second_id = history_store.open_alert(
        pond_id="pond01",
        rule_id="RULE_COMPOUND_HEAT_HYPOXIA",
        severity="CRITICAL",
        parameters_involved=["temperature", "dissolved_oxygen"],
        snapshot=escalated_snap,
        recommended_actions=[],
        message="Recurred heat hypoxia.",
        started_at=t0 + timedelta(minutes=15),
    )
    assert second_id != event_id


def test_history_endpoints_and_retention(tmp_path):
    _setup_temp_db(tmp_path)
    now = datetime.now(timezone.utc)
    old_ts = now - timedelta(days=95)

    safe_eval = evaluate_readings(
        temperature=29.0,
        ph=7.6,
        dissolved_oxygen=6.2,
        turbidity=35.0,
        ammonia=0.04,
        water_level=1.35,
    )

    # Insert an old reading (>90d) and a recent reading
    assert history_store.save_reading("pond01", {"temperature": 28.0, "do": 6.0}, safe_eval, now=old_ts) is True
    assert history_store.save_reading("pond01", {"temperature": 29.4, "do": 6.3}, safe_eval, now=now) is True

    # Open & resolve an old alert (>90d) to verify retention never deletes alert_events
    history_store.open_alert(
        pond_id="pond01",
        rule_id="RULE_DO_CRITICAL",
        severity="CRITICAL",
        parameters_involved=["dissolved_oxygen"],
        snapshot={"do": 2.1},
        recommended_actions=[],
        message="Old critical DO event",
        started_at=now - timedelta(days=2),
    )
    history_store.resolve_alert(
        pond_id="pond01",
        rule_id="RULE_DO_CRITICAL",
        resolved_at=now - timedelta(days=2) + timedelta(seconds=300),
    )

    # Retention deletes reading > 90d, preserves recent reading and all alert_events
    deleted = history_store.cleanup_old_readings(days=90)
    assert deleted == 1

    client = TestClient(app)

    r_res = client.get("/api/history/readings?pond_id=pond01&hours=24")
    assert r_res.status_code == 200
    assert len(r_res.json()) == 1
    assert r_res.json()[0]["temperature"] == 29.4

    h_res = client.get("/api/history/hourly?pond_id=pond01&days=30")
    assert h_res.status_code == 200
    assert len(h_res.json()) == 1
    assert h_res.json()[0]["reading_count"] == 1

    a_res = client.get("/api/history/alerts?pond_id=pond01&days=7")
    assert a_res.status_code == 200
    alerts_data = a_res.json()
    assert len(alerts_data) == 1
    assert alerts_data[0]["rule_id"] == "RULE_DO_CRITICAL"
    assert alerts_data[0]["duration_seconds"] == 300.0

    s_res = client.get("/api/history/alerts/summary?days=30")
    assert s_res.status_code == 200
    summary = s_res.json()
    assert summary["by_rule_id"]["RULE_DO_CRITICAL"] == 1
    assert summary["by_parameter"]["dissolved_oxygen"] == 1
    assert summary["total_critical_seconds"] == 300.0
