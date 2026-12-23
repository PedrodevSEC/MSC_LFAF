from app.extensions import db


class SessionClosure(db.Model):
    __tablename__ = "session_closures"
    session_id = db.Column(db.Integer, db.ForeignKey("sessions.id"), primary_key=True)
    requested_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    app_ready = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    unity_ready = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())


class MeasurementBatch(db.Model):
    __tablename__ = "measurement_batches"
    session_id = db.Column(db.Integer, db.ForeignKey("sessions.id"), primary_key=True)
    batch_id = db.Column(db.String(100), primary_key=True)
    payload = db.Column(db.JSON, nullable=False)
    received = db.Column(db.Integer, nullable=False)
