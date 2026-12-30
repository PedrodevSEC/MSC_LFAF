from flask import Blueprint, jsonify

from models.map_scene import MapScene
from models.baseline_attempt import BaselineAttempt
from models.session_closure import SessionClosure
from app.extensions import db
from models.user import User
from services.session_service import SessionService, SessionStartConflict, SessionProtocolUnavailable


lobby_bp = Blueprint("lobby", __name__, url_prefix="/lobby")
ENTRY_SCENES = {
    "spider_puzzles_01": "Bancada de Puzzles",
    "spider_maze_01": "mapa_novo_2",
    "spider_night_room_01": "Quarto à Noite",
}


def arachnophobia(user):
    return user.phobia.name.strip().casefold() in ("aracnofobia", "arachnophobia")


@lobby_bp.get("/users")
def participants():
    # O lobby precisa identificar o participante, sem receber idade ou medidas.
    users = User.query.order_by(User.name, User.id).all()
    return jsonify({"users": [{"user_id": user.id, "user_name": user.name}
                              for user in users if arachnophobia(user)]})


@lobby_bp.get("/users/<int:user_id>/active-session")
def active_session(user_id):
    user = User.query.filter_by(id=user_id).first()
    if user is None or not arachnophobia(user):
        return jsonify({"collection_allowed": False, "error": "Participant not found"}), 404
    identity = {"user_id": user.id, "user_name": user.name}
    try:
        protocol = SessionService.require_protocol()
        _, session, expected = SessionService.progress(user.id, protocol)
    except SessionStartConflict as error:
        return jsonify(identity | {"collection_allowed": False, "status": error.code}), 409
    except SessionProtocolUnavailable:
        return jsonify(identity | {"collection_allowed": False, "status": "protocol_unavailable"}), 503
    if session is None:
        return jsonify(identity | {"collection_allowed": False,
            "status": "protocol_completed" if expected is None else "waiting_for_app",
            "expected_section": expected})

    if db.session.get(SessionClosure, session.id) is not None:
        return jsonify(identity | {"collection_allowed": False, "status": "closing",
                                   "session_id": session.id, "map_id": session.map_name, "section": session.section})

    if session.map_name == "spider_basement_01":
        first = MapScene.query.filter_by(map_id=session.map_id).order_by(MapScene.stage_order).first()
        scene = first.unity_scene_name if first else None
    else:
        scene = ENTRY_SCENES.get(session.map_name)
    if not scene:
        return jsonify(identity | {"collection_allowed": False, "status": "map_unavailable"}), 409
    attempt = BaselineAttempt.latest(session.id)
    # Consulta somente leitura: selecionar no jogo não abre nem encerra coleta.
    return jsonify(identity | {
        "collection_allowed": True, "status": "authorized",
        "session_id": session.id, "section": session.section,
        "map_id": session.map_name, "map_name": session.map.name,
        "entry_scene": scene,
        "baseline_required": attempt is not None,
        "baseline_status": attempt.status if attempt else "legacy",
        "baseline_scene": "Baseline Fisiologico" if attempt else None,
        "exposure_allowed": attempt is None or attempt.status in ("valid","exposure"),
    })
