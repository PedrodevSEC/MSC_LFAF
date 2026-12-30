import math

from flask import (
    Blueprint,
    jsonify,
    request,
    current_app
)

from app.extensions import db
from services import baseline_service
from models.session_closure import SessionClosure, MeasurementBatch


from services.session_service import SessionService, SessionStartConflict, SessionProtocolUnavailable
from services.heart_rate_service import HeartRateService
from services.agent_service import AgentService
from services.agent_streams import MEASUREMENTS, enqueue

heart_rates_bp = Blueprint(
    "heart_rates",
    __name__,
    url_prefix="/sessions"
)


@heart_rates_bp.route(
    "/<int:session_id>/heart-rate",
    methods=["POST"]
)
def receive_heart_rate(session_id):
    """
    ---
    tags:
      - Heart Rates
    summary: Recebe batimentos de uma sessão
    description: Recebe uma lista de medidas de bpm para a sessão informada e processa com os agentes.
    consumes:
      - application/json
    parameters:
      - in: path
        name: session_id
        type: integer
        required: true
        description: Identificador da sessão.
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - measurements
          properties:
            measurements:
              type: array
              items:
                type: object
                required:
                  - bpm
                properties:
                  bpm:
                    type: number
                    example: 72.5
    responses:
      201:
        description: Medidas processadas com sucesso.
      400:
        description: Payload inválido.
      404:
        description: Sessão não encontrada.
      500:
        description: Falha ao processar as medições.
    """
    session = SessionService.lock_session(session_id)

    if not session:
        return jsonify({
            "error": "Session not found"
        }), 404

    data = request.get_json(silent=True)
    batch_id = data.get("batch_id") if isinstance(data, dict) else None
    if batch_id is not None:
        if not isinstance(batch_id, str) or not batch_id or len(batch_id) > 100:
            return jsonify({"error": "Invalid batch_id"}), 400
        existing = db.session.get(MeasurementBatch, (session_id, batch_id))
        if existing is not None:
            if existing.payload != data.get("measurements"):
                return jsonify({"error": "batch_id already used with different measurements"}), 409
            return jsonify({"status": "ok", "session_id": session_id,
                            "received": existing.received, "duplicate": True}), 200
    closure = db.session.get(SessionClosure, session_id)
    if closure is not None and closure.app_ready:
        return jsonify({"error": "Collection already drained"}), 409

    if session.ended_at is not None:
        return jsonify({
            "error": "Session already finished"
        }), 400

    try:
        SessionService.validate_collection(session)
    except SessionStartConflict as error:
        db.session.rollback()
        return jsonify({
            "error": str(error), "error_code": error.code,
            "collection_allowed": False,
        }), 409
    except SessionProtocolUnavailable as error:
        db.session.rollback()
        return jsonify({"error": str(error), "collection_allowed": False}), 503

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A JSON object is required"
        }), 400

    measurements = data.get("measurements")

    if not isinstance(measurements, list) or not measurements:
        return jsonify({
            "error": "measurements must be a non-empty list"
        }), 400

    # Validar a estrutura antes de persistir os dados.
    for measurement in measurements:

        if not isinstance(measurement, dict):
            return jsonify({
                "error": "Each measurement must be an object"
            }), 400

        bpm = measurement.get("bpm")

        if (
            isinstance(bpm, bool)
            or not isinstance(bpm, (int, float))
            or not math.isfinite(bpm)
        ):
            return jsonify({
                "error": "Each measurement must contain a valid numeric bpm"
            }), 400

    try:
        heart_rates = HeartRateService.save_measurements(
            session_id=session_id,
            measurements=measurements
        )

        if batch_id is not None:
            db.session.add(MeasurementBatch(session_id=session_id, batch_id=batch_id,
                payload=measurements, received=len(heart_rates)))
            db.session.flush()

        attempt = baseline_service.record_batch(session, heart_rates)
        if attempt is not None and attempt.status != "exposure":
            db.session.commit()
            return jsonify({"status":"ok", "session_id":session_id,
                "received":len(heart_rates), "agents":{"status":"baseline_"+attempt.status,"adaptation":None}}),201

        if current_app.config["AGENT_TRANSPORT"] == "redis" and session.baseline_bpm is not None:
            # A confirmação HTTP significa que a amostra e a notificação
            # foram gravadas. A decisão é calculada pelos consumidores.
            enqueue(session.id, MEASUREMENTS)
            db.session.commit()
            agent_result = {"status": "queued", "session_id": session.id, "adaptation": None}
        else:
            # A calibração mantém a resposta que o Flutter já usa.
            agent_result = AgentService().process_measurements(session)

        return jsonify({
            "status": "ok",
            "session_id": session_id,
            "received": len(heart_rates),
            "agents": agent_result,
        }), 201

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Error processing heart-rate batch for session %s",
            session_id
        )

        return jsonify({
            "error": "Failed to process heart-rate measurements"
        }), 500