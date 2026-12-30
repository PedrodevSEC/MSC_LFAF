from flask import Blueprint, jsonify, request
from app.extensions import db
from models.baseline_attempt import BaselineAttempt
from models.session_closure import SessionClosure
from services import baseline_service as baseline
from services.session_service import SessionService, SessionStartConflict, SessionProtocolUnavailable

baseline_bp = Blueprint("baseline", __name__, url_prefix="/sessions")


@baseline_bp.get("/<int:session_id>/baseline")
def get_state(session_id):
    session = SessionService.get_session(session_id)
    if session is None:
        return jsonify({"error":"Session not found"}),404
    return jsonify(baseline.state(BaselineAttempt.latest(session_id),session))


@baseline_bp.post("/<int:session_id>/baseline/<operation>")
def command(session_id, operation):
    if operation not in ("start", "complete", "interrupt", "exposure"):
        return jsonify({"error":"Unknown baseline operation"}),404
    data = request.get_json(silent=True)
    key = data.get("attempt_id") if isinstance(data,dict) else None
    if not isinstance(key,str) or not 1 <= len(key) <= 100:
        return jsonify({"error":"Provide attempt_id"}),400
    session = SessionService.lock_session(session_id)
    if session is None:
        return jsonify({"error":"Session not found"}),404
    if session.ended_at is not None or db.session.get(SessionClosure,session_id):
        return jsonify({"error":"Session is closing or finished"}),409
    try:
        SessionService.validate_collection(session)
    except (SessionStartConflict,SessionProtocolUnavailable):
        return jsonify({"error":"Session not authorized"}),409
    attempt = BaselineAttempt.latest(session_id)
    if attempt is None:
        return jsonify({"error":"Session does not use the baseline room protocol"}),409
    if operation == "start":
        existing=BaselineAttempt.query.filter_by(attempt_key=key).first()
        if existing:
            if existing.id!=attempt.id:
                return jsonify({"error":"Stale attempt"}),409
            return jsonify(baseline.state(attempt,session))
        if attempt.status in ("collecting","valid","exposure") or not baseline.sensor_recent(attempt,baseline.utcnow()):
            return jsonify({"error":"Wait for a recent sensor signal or interrupt the active attempt"}),409
        if attempt.status == "pending":
            attempt.status="superseded"
            attempt.reason="setup_placeholder_not_a_recording"
        newer=baseline.new_attempt(session_id,key,"collecting")
        newer.started_at=baseline.utcnow()
        newer.last_received_at=attempt.last_received_at
        newer.last_capture_at=attempt.last_capture_at
        newer.last_bpm=attempt.last_bpm
        db.session.add(newer);db.session.flush();attempt=newer
    elif key!=attempt.attempt_key:
        return jsonify({"error":"Stale attempt"}),409
    elif operation=="complete":
        error=baseline.complete(attempt,session)
        if error:
            db.session.commit()
            return jsonify(baseline.state(attempt,session)|{"error":error}),409
    elif operation=="interrupt":
        if attempt.status!="exposure":
            attempt.status="interrupted";attempt.reason="operator_or_connection_interruption"
            session.baseline_bpm=None;session.baseline_completed_at=None
    elif operation=="exposure":
        if attempt.status not in ("valid","exposure") or not baseline.sensor_recent(attempt,baseline.utcnow()):
            return jsonify({"error":"Valid baseline required"}),409
        baseline.expose(attempt)
    db.session.commit()
    return jsonify(baseline.state(attempt,session))
