"""Recuperação administrativa: não é exposta pela API pública."""
import json
import click
from datetime import datetime
from flask import current_app
from flask.cli import with_appcontext
from app.extensions import db
from models.baseline_attempt import BaselineAttempt, BaselineSample
from models.game_event import GameEvent
from models.heart_rate import HeartRate
from models.session_closure import SessionClosure, MeasurementBatch
from models.user import User
from services import baseline_service
from services.session_service import SessionService


def recover_pre_exposure_session(session_id, user_name, section, operation_id, reason, apply=False):
    if not operation_id or len(operation_id) > 90 or not reason.strip():
        raise ValueError("Informe operation_id único e motivo da recuperação.")
    # Mantemos a ordem de bloqueio usada na abertura de sessões.
    users = User.query.filter_by(name=user_name).with_for_update().all()
    if len(users) != 1:
        raise ValueError("O nome precisa identificar exatamente um participante.")
    session = SessionService.lock_session(session_id)
    if session is None or session.user_id != users[0].id or session.section != section:
        raise ValueError("Sessão, participante e etapa não correspondem.")
    previous = GameEvent.query.filter_by(session_id=session_id, event_id=operation_id).first()
    if previous is not None:
        if previous.event_type != "session_recovered_before_exposure":
            raise ValueError("operation_id já utilizado em outro evento.")
        return {"session_id": session_id, "already_applied": True, "audit_event_id": previous.id}
    if session.ended_at is not None:
        raise ValueError("Não recuperamos sessões concluídas por este comando.")
    SessionService.validate_collection(session)
    attempts = BaselineAttempt.query.filter_by(session_id=session_id).order_by(BaselineAttempt.id).all()
    if any(a.exposed_at is not None or a.status == "exposure" for a in attempts):
        raise ValueError("Já houve exposição; é necessária revisão do pesquisador.")
    if not attempts or attempts[-1].status not in ("pending", "interrupted"):
        raise ValueError("A tentativa atual precisa estar pendente ou interrompida.")
    if not current_app.config["BASELINE_PROTOCOL_ENABLED"]:
        raise ValueError("Baseline por sessão precisa estar habilitado.")
    closure = db.session.get(SessionClosure, session_id)
    if closure is None:
        raise ValueError("Não há encerramento pendente para recuperar.")
    counts = {
        "heart_rates": HeartRate.query.filter_by(session_id=session_id).count(),
        "measurement_batches": MeasurementBatch.query.filter_by(session_id=session_id).count(),
        "game_events": GameEvent.query.filter_by(session_id=session_id).count(),
        "baseline_attempts": len(attempts),
        "baseline_samples": db.session.query(BaselineSample).join(BaselineAttempt).filter(BaselineAttempt.session_id == session_id).count(),
    }
    audit = {
        "user_id": session.user_id, "user_name": user_name, "section": section,
        "map_id": session.map_name, "reason": reason, "operation_id": operation_id,
        "previous_closure": {"session_id": closure.session_id,
            "requested_at": closure.requested_at.isoformat(),
            "app_ready": closure.app_ready, "unity_ready": closure.unity_ready},
        "previous_baseline": {"baseline_bpm": session.baseline_bpm,
            "baseline_samples_count": session.baseline_samples_count,
            "baseline_completed_at": session.baseline_completed_at.isoformat() if session.baseline_completed_at else None},
        "preserved_counts": counts, "previous_attempt_ids": [a.id for a in attempts],
        "new_attempt_key": "recovery-" + operation_id,
    }
    if not apply:
        return {"dry_run": True, "session_id": session_id, "audit": audit}
    now = datetime.utcnow()
    db.session.add(GameEvent(session_id=session_id, event_id=operation_id,
        event_type="session_recovered_before_exposure", occurred_at=now, received_at=now, data=audit))
    # O estado antigo é arquivado integralmente no evento acima. Retiramos
    # somente o bloqueio ativo; nenhuma medição ou tentativa é apagada.
    db.session.delete(closure)
    db.session.add(baseline_service.new_attempt(session_id, audit["new_attempt_key"]))
    session.baseline_bpm = None
    session.baseline_samples_count = 0
    session.baseline_completed_at = None
    db.session.commit()
    return {"applied": True, "session_id": session_id, "section": section,
        "new_attempt_key": audit["new_attempt_key"], "preserved_counts": counts}


@click.command("recover-pre-exposure-session")
@click.option("--session-id", type=int, required=True)
@click.option("--user-name", required=True)
@click.option("--section", type=click.IntRange(1, 4), required=True)
@click.option("--operation-id", required=True)
@click.option("--reason", required=True)
@click.option("--apply", is_flag=True, help="Sem esta opção, apenas mostra a conferência.")
@with_appcontext
def recovery_command(**options):
    """Repete uma preparação interrompida, preservando sessão e histórico."""
    try:
        result = recover_pre_exposure_session(**options)
        click.echo(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as error:
        db.session.rollback()
        raise click.ClickException(str(error)) from error
