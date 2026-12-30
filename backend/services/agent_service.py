from datetime import datetime
from statistics import mean

from flask import current_app

from app.extensions import db
from config.map_profiles import catalog_version, resolve_map_command
from models.adaptation_cycle import AdaptationCycle, AdaptationDecisionAudit, MapAdaptationCommand
from models.heart_rate import HeartRate
from models.baseline_attempt import BaselineAttempt
from models.adaptation_decision import AdaptationDecision

from agents.monitoring_agent import MonitoringAgent
from agents.emotion_agent import EmotionAgent
from agents.adaptation_agent import AdaptationAgent
from services.realtime_service import session_event_bus


BASELINE_REQUIRED_SAMPLES = 30
POLICY_VERSION = "bpm-thresholds-v1"


class AgentService:

    def __init__(self):
        self.monitoring_agent = MonitoringAgent()
        self.emotion_agent = EmotionAgent()
        self.adaptation_agent = AdaptationAgent()

    def process_measurements(self, session):
        window, response = self.prepare_window(session)
        if window is None:
            db.session.commit()
            self.publish_result(response)
            return response
        monitoring = self.monitor(window)
        emotion = self.estimate(window, monitoring)
        response = self.decide(session, window, monitoring, emotion)
        db.session.commit()
        self.publish_result(response)
        return response

    def prepare_window(self, session):

        baseline_attempt = BaselineAttempt.latest(session.id)
        if baseline_attempt is not None and baseline_attempt.status != "exposure":
            return None, {"status":"awaiting_valid_baseline_and_exposure", "session_id":session.id,"adaptation":None}

        # 1. Estabelecer a referência fisiológica inicial.
        if session.baseline_bpm is None:

            valid_history = (
                HeartRate.query
                .filter(
                    HeartRate.session_id == session.id,
                    HeartRate.bpm >= 30,
                    HeartRate.bpm <= 220
                )
                .order_by(HeartRate.id.asc())
                .limit(BASELINE_REQUIRED_SAMPLES)
                .all()
            )

            sample_count = len(valid_history)

            if sample_count < BASELINE_REQUIRED_SAMPLES:
                session.baseline_samples_count = sample_count
                response = {
                    "status": "collecting_baseline",
                    "session_id": session.id,
                    "samples_collected": sample_count,
                    "samples_required": BASELINE_REQUIRED_SAMPLES,
                    "remaining": (
                        BASELINE_REQUIRED_SAMPLES - sample_count
                    ),
                    "adaptation": None,
                }

                return None, response

            baseline_values = [
                record.bpm for record in valid_history
            ]

            session.baseline_bpm = round(
                mean(baseline_values), 2
            )
            session.baseline_samples_count = (
                BASELINE_REQUIRED_SAMPLES
            )
            session.baseline_completed_at = datetime.utcnow()

            response = {
                "status": "baseline_established",
                "session_id": session.id,
                "baseline_bpm": session.baseline_bpm,
                "samples_collected": (
                    session.baseline_samples_count
                ),
                "adaptation": None,
            }

            return None, response

        cycle = AdaptationCycle.latest(session.id)
        if cycle and cycle.pending:
            return None, {
                "status": "awaiting_ack",
                "session_id": session.id,
                "decision_id": cycle.decision_id,
                "adaptation": None,
            }

        samples_required = current_app.config["ADAPTATION_WINDOW_SAMPLES"]
        query = HeartRate.query.filter(
            HeartRate.session_id == session.id,
            HeartRate.bpm.between(30, 220),
        )
        if baseline_attempt is not None:
            query = query.filter(HeartRate.id > baseline_attempt.exposure_after_sample_id,
                                 HeartRate.timestamp > baseline_attempt.exposed_at)
        elif session.baseline_completed_at:
            query = query.filter(HeartRate.timestamp > session.baseline_completed_at)
        elif not cycle:
            query = query.order_by(HeartRate.id).offset(session.baseline_samples_count)

        if cycle:
            query = query.filter(HeartRate.id > cycle.last_sample_id)
            # Preserve the last command's observation boundary across maintain decisions.
            if cycle.acknowledged_at:
                query = query.filter(HeartRate.timestamp > cycle.acknowledged_at)

        samples = query.order_by(HeartRate.id).limit(samples_required).all()
        if len(samples) < samples_required:
            return None, {
                "status": "collecting_adaptation_window",
                "session_id": session.id,
                "samples_collected": len(samples),
                "samples_required": samples_required,
                "adaptation": None,
            }

        return {
            "last_sample_id": samples[-1].id,
            "sample_ids": [sample.id for sample in samples],
            "baseline_bpm": session.baseline_bpm,
            "measurements": [{"bpm": sample.bpm} for sample in samples],
        }, None

    def monitor(self, window):
        return self.monitoring_agent.analyze(window["measurements"])

    def estimate(self, window, monitoring):
        return self.emotion_agent.analyze(monitoring, window["baseline_bpm"])

    def decide(self, session, window, monitoring, emotion):
        cycle = AdaptationCycle.latest(session.id)
        allow_increase = current_app.config["ADAPTATION_ALLOW_INCREASE"]
        proposal = self.adaptation_agent.decide(emotion, allow_increase=allow_increase)
        adaptation = proposal

        blocked_action = cycle.blocked_action if cycle else None
        if blocked_action and adaptation["action"] == blocked_action:
            adaptation = {
                "status": "decision",
                "action": "maintain",
                "reason": "The game reported the intensity limit in this direction.",
            }

        profile = current_app.config["MAP_PROFILES"].get(session.map_name)
        last_command = (
            MapAdaptationCommand.last_applied(session.id)
            if profile and "levels" in profile else None
        )
        current_level = last_command.level if last_command else (
            profile.get("initial_level") if profile else None
        )
        resolved_command = None
        if adaptation["action"] != "maintain":
            resolved_command = resolve_map_command(
                profile, adaptation["action"], current_level,
                current_parameters=last_command.payload.get("parameters") if last_command else None,
            )
            if resolved_command is None:
                adaptation = {
                    "status": "decision",
                    "action": "maintain",
                    "reason": (
                        "The map profile has no command in this direction."
                        if profile else "The map profile is unavailable."
                    ),
                }

        decision = AdaptationDecision(
            session_id=session.id,
            mean_bpm=monitoring["mean_bpm"],
            baseline_bpm=session.baseline_bpm,
            activation=emotion["activation"],
            action=adaptation["action"],
            reason=adaptation["reason"],
        )
        next_cycle = AdaptationCycle(
            decision=decision,
            last_sample_id=window["last_sample_id"],
            blocked_action=blocked_action,
        )
        if decision.action == "maintain":
            next_cycle.outcome = "maintained"
            next_cycle.acknowledged_at = cycle.acknowledged_at if cycle else None

        db.session.add(next_cycle)
        db.session.flush()
        db.session.add(AdaptationDecisionAudit(
            decision_id=decision.id,
            policy_version=POLICY_VERSION,
            catalog_version=catalog_version(profile),
            evidence={
                "map_id": session.map_name,
                # Janelas já na fila durante a atualização podem conter apenas o último ID.
                "sample_ids": window.get("sample_ids"),
                "last_sample_id": window["last_sample_id"],
                "monitoring": monitoring,
                "emotion": emotion,
                "proposal": proposal,
                "allow_increase": allow_increase,
                "thresholds_bpm": {
                    "moderate": self.emotion_agent.moderate_increase,
                    "high": self.emotion_agent.high_increase,
                },
                "previous_level": current_level,
                "requested_level": resolved_command[0] if resolved_command else None,
            },
        ))
        if resolved_command is not None:
            next_level, game_command = resolved_command
            next_cycle.map_command = MapAdaptationCommand(
                level=next_level,
                payload={
                    "command_id": f"decision-{decision.id}",
                    "session_id": session.id,
                    "map_id": session.map_name,
                    "sequence": decision.id,
                    **game_command,
                },
            )

        response = {
            "status": "processed",
            "session_id": session.id,
            "monitoring": monitoring,
            "emotion": emotion,
            "adaptation": adaptation,
            "decision_id": decision.id,
        }
        command = next_cycle.command_payload() if next_cycle.pending else None
        response["adaptation_command"] = command
        return response

    @staticmethod
    def publish_result(response):
        status = response["status"]
        if status in ("collecting_baseline", "baseline_established"):
            event = "baseline_status" if status == "collecting_baseline" else status
            session_event_bus.publish(response["session_id"], event, response)
        elif status == "processed":
            session_id = response["session_id"]
            session_event_bus.publish(session_id, "agent_result", response)
            if command := response["adaptation_command"]:
                session_event_bus.publish(session_id, "intensity_change", command)
