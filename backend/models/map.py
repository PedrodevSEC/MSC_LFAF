from app.extensions import db
from config.session_protocol import DEFAULT_SESSION_MAP_ORDER, SESSION_MAPS


class Map(db.Model):
    __tablename__ = "maps"

    id = db.Column(db.Integer, primary_key=True)
    map_key = db.Column(db.String(150), nullable=False, unique=True)
    name = db.Column(db.String(150), nullable=False)
    session_number = db.Column(db.Integer, unique=True)

    __table_args__ = (
        db.CheckConstraint("session_number BETWEEN 1 AND 4", name="ck_maps_session_number"),
    )

    @classmethod
    def protocol(cls):
        return cls.query.filter(cls.session_number.is_not(None)).order_by(cls.session_number).all()

    @classmethod
    def seed_empty_catalog(cls):
        # O padrão preenche bancos novos. Depois disso, a ordem vem do banco.
        if cls.query.first() is not None:
            return
        if db.engine.dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        for number, key in enumerate(DEFAULT_SESSION_MAP_ORDER, start=1):
            statement = insert(cls).values(map_key=key, name=SESSION_MAPS[key], session_number=number)
            db.session.execute(statement.on_conflict_do_nothing())
        db.session.commit()
