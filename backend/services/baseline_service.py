from datetime import datetime, timedelta
from statistics import mean
from flask import current_app
from sqlalchemy import func
from app.extensions import db
from models.baseline_attempt import BaselineAttempt, BaselineSample
from models.heart_rate import HeartRate


def utcnow():
    return datetime.utcnow()


def new_attempt(session_id, key, status="pending"):
    return BaselineAttempt(session_id=session_id, attempt_key=key, status=status,
        duration_seconds=current_app.config["BASELINE_DURATION_SECONDS"],
        min_samples=current_app.config["BASELINE_MIN_SAMPLES"],
        max_gap_seconds=current_app.config["BASELINE_MAX_GAP_SECONDS"])


def seed(session_id):
    if current_app.config["BASELINE_PROTOCOL_ENABLED"] and BaselineAttempt.latest(session_id) is None:
        db.session.add(new_attempt(session_id, f"pending-{session_id}"))


def record_batch(session, records):
    attempt = BaselineAttempt.latest(session.id)
    if attempt is None:
        return None
    now = utcnow()
    if records:
        last = records[-1]
        attempt.last_received_at = now
        attempt.last_capture_at = last.timestamp
        attempt.last_bpm = last.bpm
    if attempt.status == "collecting":
        end = attempt.started_at + timedelta(seconds=attempt.duration_seconds)
        for record in records:
            # A captura vem em UTC do celular. A recepção é registrada no servidor.
            # Lotes atrasados ou relógios incompatíveis não validam a janela.
            if (30 <= record.bpm <= 220 and attempt.started_at <= record.timestamp < end
                    and -5 <= (now-record.timestamp).total_seconds() <= attempt.max_gap_seconds + 5):
                db.session.add(BaselineSample(attempt_id=attempt.id, heart_rate_id=record.id, received_at=now))
    return attempt


def sensor_recent(attempt, now):
    return bool(attempt and attempt.last_received_at and attempt.last_capture_at
        and attempt.last_bpm is not None and 30 <= attempt.last_bpm <= 220
        and 0 <= (now-attempt.last_received_at).total_seconds() <= attempt.max_gap_seconds
        and -5 <= (now-attempt.last_capture_at).total_seconds() <= attempt.max_gap_seconds+5)


def state(attempt, session):
    now = utcnow()
    if attempt is None:
        return {"session_id": session.id, "required": False, "status": "legacy"}
    count = BaselineSample.query.filter_by(attempt_id=attempt.id).count()
    return {"session_id": session.id, "required": True,
        "attempt_id": attempt.attempt_key, "status": attempt.status,
        "duration_seconds": attempt.duration_seconds, "min_samples": attempt.min_samples,
        "max_gap_seconds": attempt.max_gap_seconds, "sample_count": count,
        "baseline_bpm": attempt.mean_bpm, "reason": attempt.reason,
        "elapsed_seconds": max(0, (now-attempt.started_at).total_seconds()) if attempt.started_at else 0,
        "sensor_recent": sensor_recent(attempt, now),
        "exposure_allowed": attempt.status in ("valid", "exposure") and sensor_recent(attempt,now),
        "server_time_utc": now.isoformat()+"Z", "protocol_version": attempt.protocol_version}


def complete(attempt, session):
    if attempt.status in ("valid", "exposure"):
        return None
    if attempt.status != "collecting":
        return "not_collecting"
    now = utcnow()
    end = attempt.started_at + timedelta(seconds=attempt.duration_seconds)
    if now < end:
        return "window_incomplete"
    rows = (db.session.query(HeartRate, BaselineSample.received_at)
        .join(BaselineSample, BaselineSample.heart_rate_id == HeartRate.id)
        .filter(BaselineSample.attempt_id == attempt.id).order_by(HeartRate.id).all())
    captures = [row.timestamp for row, _ in rows]
    receives = [min(received, end) for _, received in rows]
    distinct = len(set(captures)) == len(captures)
    def continuous(values):
        points = [attempt.started_at] + values + [end]
        return all(0 <= (b-a).total_seconds() <= attempt.max_gap_seconds for a,b in zip(points, points[1:]))
    quality = (len(rows) >= attempt.min_samples and distinct and continuous(captures) and continuous(receives))
    if not quality:
        # Dá tempo para o último lote chegar. Não completa por quantidade apenas.
        if now < end + timedelta(seconds=attempt.max_gap_seconds):
            return "awaiting_samples"
        attempt.status = "interrupted"
        attempt.reason = "insufficient_or_discontinuous_samples"
        return "quality_failed"
    attempt.sample_count = len(rows)
    attempt.mean_bpm = round(mean(row.bpm for row,_ in rows), 2)
    attempt.completed_at = now
    attempt.status = "valid"
    session.baseline_bpm = attempt.mean_bpm
    session.baseline_samples_count = len(rows)
    session.baseline_completed_at = now
    return None


def expose(attempt):
    if attempt.status == "exposure":
        return
    attempt.status = "exposure"
    attempt.exposed_at = utcnow()
    attempt.exposure_after_sample_id = db.session.query(func.max(HeartRate.id)).filter_by(session_id=attempt.session_id).scalar() or 0
