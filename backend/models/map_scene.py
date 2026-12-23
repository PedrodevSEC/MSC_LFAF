from app.extensions import db
from models.map import Map


BASEMENT_SCENES = (
    ("basement_intro", "Sala TV - Porao Adaptativo", 1, "preparation"),
    ("basement", "Porao Adaptativo", 2, "exposure"),
)


class MapScene(db.Model):
    __tablename__ = "map_scenes"
    __table_args__ = (
        db.UniqueConstraint("map_id", "scene_key", name="uq_map_scene_key"),
        db.UniqueConstraint("map_id", "stage_order", name="uq_map_scene_order"),
        db.UniqueConstraint("map_id", "unity_scene_name", name="uq_map_scene_name"),
        db.CheckConstraint("stage_order > 0", name="ck_map_scene_order"),
    )

    id = db.Column(db.Integer, primary_key=True)
    map_id = db.Column(db.Integer, db.ForeignKey("maps.id"), nullable=False)
    scene_key = db.Column(db.String(100), nullable=False)
    unity_scene_name = db.Column(db.String(150), nullable=False)
    stage_order = db.Column(db.Integer, nullable=False)
    phase = db.Column(db.String(50), nullable=False)

    def to_dict(self):
        return {
            "id": self.id, "scene_key": self.scene_key,
            "unity_scene_name": self.unity_scene_name,
            "stage_order": self.stage_order, "phase": self.phase,
        }

    @classmethod
    def seed_basement(cls):
        basement = Map.query.filter_by(map_key="spider_basement_01").first()
        if basement is None:
            return
        if db.engine.dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        for key, name, order, phase in BASEMENT_SCENES:
            statement = insert(cls).values(map_id=basement.id, scene_key=key,
                unity_scene_name=name, stage_order=order, phase=phase)
            db.session.execute(statement.on_conflict_do_nothing())
        db.session.commit()
