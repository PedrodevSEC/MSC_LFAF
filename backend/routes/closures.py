from flask import Blueprint, jsonify, request
from app.extensions import db
from models.session_closure import SessionClosure
from models.baseline_attempt import BaselineAttempt
from services.session_service import SessionService, SessionStartConflict, SessionProtocolUnavailable

closures_bp = Blueprint("closures", __name__, url_prefix="/sessions")


def state(session):
    closure = db.session.get(SessionClosure, session.id)
    return {"session_id": session.id, "closing": closure is not None,
            "app_ready": bool(closure and closure.app_ready),
            "unity_ready": bool(closure and closure.unity_ready),
            "finished": session.ended_at is not None}


@closures_bp.get("/<int:session_id>/closure")
def closure_state(session_id):
    session = SessionService.get_session(session_id)
    if session is None:
        return jsonify({"error": "Session not found"}), 404
    return jsonify(state(session))


@closures_bp.post("/<int:session_id>/closure")
def coordinate_closure(session_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("source") not in ("app", "unity") or type(data.get("ready")) is not bool:
        return jsonify({"error": "Provide source app/unity and boolean ready"}), 400
    session = SessionService.lock_session(session_id)
    if session is None:
        return jsonify({"error": "Session not found"}), 404
    if session.ended_at is not None:
        return jsonify(state(session))
    try:
        SessionService.validate_collection(session)
    except (SessionStartConflict, SessionProtocolUnavailable):
        return jsonify({"error": "Session is not authorized"}), 409
    closure = db.session.get(SessionClosure, session_id)
    if closure is None:
        closure = SessionClosure(session_id=session_id)
        db.session.add(closure)
    # As confirmações são monotônicas: um reenvio nunca desfaz a outra ponta.
    attempt = BaselineAttempt.latest(session_id)
    if attempt and attempt.status != "exposure":
        attempt.status = "interrupted"
        attempt.reason = "session_closing_before_exposure"
    if data["ready"]:
        setattr(closure, data["source"] + "_ready", True)
    if closure.app_ready and closure.unity_ready:
        session.ended_at = db.func.now()
    db.session.commit()
    return jsonify(state(session))
