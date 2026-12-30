from datetime import datetime
from app.extensions import db


class BaselineAttempt(db.Model):
    __tablename__ = "baseline_attempts"
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("sessions.id"), nullable=False, index=True)
    attempt_key = db.Column(db.String(100), nullable=False, unique=True)
    status = db.Column(db.String(30), nullable=False, default="pending")
    protocol_version = db.Column(db.String(80), nullable=False, default="session-fc-v1")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    exposed_at = db.Column(db.DateTime)
    exposure_after_sample_id = db.Column(db.Integer)
    duration_seconds = db.Column(db.Integer, nullable=False)
    min_samples = db.Column(db.Integer, nullable=False)
    max_gap_seconds = db.Column(db.Float, nullable=False)
    sample_count = db.Column(db.Integer, nullable=False, default=0)
    mean_bpm = db.Column(db.Float)
    reason = db.Column(db.String(200))
    last_received_at = db.Column(db.DateTime)
    last_capture_at = db.Column(db.DateTime)
    last_bpm = db.Column(db.Float)

    @classmethod
    def latest(cls, session_id):
        return cls.query.filter_by(session_id=session_id).order_by(cls.id.desc()).first()


class BaselineSample(db.Model):
    __tablename__ = "baseline_samples"
    attempt_id = db.Column(db.Integer, db.ForeignKey("baseline_attempts.id"), primary_key=True)
    heart_rate_id = db.Column(db.Integer, db.ForeignKey("heart_rates.id"), primary_key=True)
    received_at = db.Column(db.DateTime, nullable=False)
