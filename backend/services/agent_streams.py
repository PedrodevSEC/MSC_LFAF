from flask import current_app
from redis.exceptions import ResponseError

from app.extensions import db
from models.adaptation_cycle import AdaptationCycle
from models.agent_event import AgentEvent
from services.agent_service import AgentService
from services.session_service import SessionService


MEASUREMENTS = "medicoes_registradas"
MONITORING = "janela_analisada"
ESTIMATE = "estimativa_atualizada"
RESULT = "decisao_registrada"
ACK = "decisao_confirmada"

SUBSCRIPTIONS = {
    "monitoring": (MEASUREMENTS, ACK),
    "emotion": (MONITORING,),
    "adaptation": (ESTIMATE,),
}


def enqueue(session_id, kind, payload=None):
    db.session.add(AgentEvent(session_id=session_id, kind=kind, payload=payload or {}))


class AgentStreams:
    """Transporta referências; PostgreSQL guarda dados e confirma o consumo."""

    def __init__(self, redis, consumer):
        self.redis = redis
        self.consumer = consumer
        self.prefix = current_app.config["REDIS_STREAM_PREFIX"]
        self.agents = AgentService()

    def key(self, kind):
        return f"{self.prefix}:{kind}"

    def subscribe(self, role):
        for kind in SUBSCRIPTIONS[role]:
            try:
                self.redis.xgroup_create(self.key(kind), role, id="0", mkstream=True)
            except ResponseError as error:
                if not str(error).startswith("BUSYGROUP"):
                    raise

    def publish(self, limit=50):
        # Um crash após XADD pode duplicar a referência. O consumidor usa
        # a linha da outbox como recibo idempotente na transação do resultado.
        events = (AgentEvent.query.filter_by(published=False)
                  .order_by(AgentEvent.id).limit(limit)
                  .with_for_update(skip_locked=True).all())
        for event in events:
            self.redis.xadd(self.key(event.kind), {"event_id": str(event.id)})
            event.published = True
        db.session.commit()
        return len(events)

    def consume(self, role, *, idle_ms=15000, block_ms=1000):
        streams = {self.key(kind): ">" for kind in SUBSCRIPTIONS[role]}
        for stream in streams:
            # Recupera trabalho entregue cujo consumidor caiu antes do XACK.
            _, entries, *_ = self.redis.xautoclaim(
                stream, role, self.consumer, idle_ms, "0-0", count=1
            )
            if entries:
                self._deliver(role, stream, *entries[0])
                return True

        batches = self.redis.xreadgroup(
            role, self.consumer, streams, count=1, block=block_ms
        )
        for stream, entries in batches:
            for message_id, fields in entries:
                self._deliver(role, stream, message_id, fields)
        return bool(batches)

    def _deliver(self, role, stream, message_id, fields):
        self.process(int(fields["event_id"]), role, stream)
        self.redis.xack(stream, role, message_id)

    def process(self, event_id, role, stream):
        event = db.session.get(AgentEvent, event_id)
        if event is None or event.kind not in SUBSCRIPTIONS[role] or stream != self.key(event.kind):
            db.session.rollback()
            raise ValueError(f"Unexpected agent event: {event_id}")

        session = SessionService.lock_session(event.session_id)
        db.session.refresh(event)
        if not event.processed and session and session.ended_at is None:
            if role == "monitoring":
                self._monitor(session)
            elif role == "emotion":
                self._estimate(session, event.payload)
            else:
                self._decide(session, event.payload)
        event.processed = True
        db.session.commit()

    def _monitor(self, session):
        # As etapas de uma mesma janela nunca competem entre si.
        in_flight = (AgentEvent.query.filter_by(session_id=session.id, processed=False)
                     .filter(AgentEvent.kind.in_((MONITORING, ESTIMATE))).first())
        if in_flight:
            return
        window, _ = self.agents.prepare_window(session)
        if window is None:
            return
        enqueue(session.id, MONITORING, {
            "window": window,
            "monitoring": self.agents.monitor(window),
        })

    def _estimate(self, session, payload):
        enqueue(session.id, ESTIMATE, {
            **payload,
            "emotion": self.agents.estimate(payload["window"], payload["monitoring"]),
        })

    def _decide(self, session, payload):
        cycle = AdaptationCycle.latest(session.id)
        window = payload["window"]
        if cycle and (cycle.pending or cycle.last_sample_id >= window["last_sample_id"]):
            return
        response = self.agents.decide(session, window, payload["monitoring"], payload["emotion"])
        enqueue(session.id, RESULT, response)
        if response["adaptation_command"] is None:
            # Leituras podem ter chegado enquanto a janela estava em trânsito.
            enqueue(session.id, MEASUREMENTS)
