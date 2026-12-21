from app.extensions import db


class AgentEvent(db.Model):
    """Outbox persistida junto com o resultado e recibo de consumo."""
    __tablename__ = "agent_events"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("sessions.id"), nullable=False)
    kind = db.Column(db.String(32), nullable=False)
    payload = db.Column(db.JSON, nullable=False)
    published = db.Column(db.Boolean, nullable=False, default=False)
    processed = db.Column(db.Boolean, nullable=False, default=False)

    __table_args__ = (
        db.Index("ix_agent_events_outbox", "published", "id"),
        db.Index("ix_agent_events_session", "session_id", "kind", "processed", "id"),
    )
