from datetime import datetime

from app.extensions import db


class Session(db.Model):

    __tablename__ = "sessions"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    section = db.Column(
        db.Integer,
        nullable=False
    )

    # map_name é o identificador histórico usado no contrato da Unity.
    # O vínculo relacional é preenchido ao abrir a sessão ou pela migração.
    map_id = db.Column(db.Integer, db.ForeignKey("maps.id"), index=True)
    map = db.relationship("Map")

    map_name = db.Column(
        db.String(150),
        nullable=False
    )

    started_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    ended_at = db.Column(
        db.DateTime,
        nullable=True
    )

    user = db.relationship(
        "User",
        back_populates="sessions"
    )

    heart_rates = db.relationship(
        "HeartRate",
        back_populates="session",
        cascade="all, delete-orphan"
    )

    baseline_bpm = db.Column(
    db.Float,
    nullable=True
    )

    baseline_samples_count = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    baseline_completed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    @property
    def phobia(self):
        return self.user.phobia