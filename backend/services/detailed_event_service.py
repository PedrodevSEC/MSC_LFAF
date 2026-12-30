"""Validação do diário detalhado da Unity, sem alterar o protocolo legado."""
from datetime import datetime, timedelta, timezone
import math

MAP_SCENES = {
    "spider_puzzles_01": {"Bancada de Puzzles": "exposure"},
    "spider_maze_01": {"mapa_novo_2": "exposure"},
    "spider_night_room_01": {"Quarto à Noite": "exposure"},
    "spider_basement_01": {"Sala TV - Porao Adaptativo": "preparation", "Porao Adaptativo": "exposure"},
}


def validate_detailed_event(session, payload, occurred_at):
    data = payload["data"]
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        return "Unsupported detailed event schema", 400
    if type(data.get("session_id")) is not int or data["session_id"] != session.id:
        return "Detailed event belongs to a different session", 409
    if data.get("map_id") != session.map_name:
        return "Detailed event belongs to a different map", 409
    scenes = MAP_SCENES.get(session.map_name, {})
    expected_phase = "baseline" if data.get("scene_name") == "Baseline Fisiologico" and scenes else scenes.get(data.get("scene_name"))
    if expected_phase is None or data.get("phase") != expected_phase:
        return "Scene or phase does not belong to this session map", 409
    if data.get("event_id") != payload["event_id"] or data.get("event_type") != payload["event_type"]:
        return "Detailed event identifiers do not match the envelope", 409
    if not isinstance(data.get("run_id"), str) or not 1 <= len(data["run_id"]) <= 100:
        return "run_id is required", 400
    elapsed = data.get("elapsed_seconds")
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
        return "elapsed_seconds must be finite and nonnegative", 400
    try:
        captured = datetime.fromisoformat(data.get("timestamp_utc"))
        if captured.utcoffset() is None:
            raise ValueError()
        captured = captured.astimezone(timezone.utc).replace(tzinfo=None)
        if captured != occurred_at:
            return "Capture timestamps do not match", 409
    except (TypeError, ValueError, OverflowError):
        return "timestamp_utc must have a UTC offset", 400
    # O relógio do headset pode diferir alguns segundos do servidor. Eventos
    # históricos não reabrem a coleta nem alteram o encerramento da sessão.
    tolerance = timedelta(seconds=5)
    if occurred_at < session.started_at - tolerance:
        return "Event predates this session", 409
    if session.ended_at is not None and occurred_at > session.ended_at + tolerance:
        return "Event was captured after this session ended", 409
    return None
