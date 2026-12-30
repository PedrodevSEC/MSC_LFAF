import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app import create_app
from app.extensions import db
from config.config import Config
from models.game_event import GameEvent
from models.heart_rate import HeartRate
from models.map import Map
from models.map_scene import MapScene
from models.phobia import Phobia
from models.session import Session
from models.user import User


class BasementSceneTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
            self.app = create_app()
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()
        phobia = Phobia(name="Aracnofobia")
        db.session.add_all([User(name="Scene test", age=25, phobia=phobia),
                            User(name="Other test", age=25, phobia=phobia)])
        db.session.commit()
        self.client.post("/sessions", json={"user_name": "Other test", "section": 1})
        for section in range(1, 5):
            opened = self.client.post("/sessions", json={"user_name": "Scene test", "section": section})
            self.assertEqual(opened.status_code, 201, opened.json)
            self.session_id = opened.json["session_id"]
            if section < 4:
                self.client.post(f"/sessions/{self.session_id}/finish")
        self.root = f"/sessions/{self.session_id}"
        self.counter = 0

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def payload(self, event_type, scene="basement_intro", target=None):
        self.counter += 1
        return {
            "event_id": f"scene-test-{self.counter}",
            "event_type": event_type,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "data": {
                "map_id": "spider_basement_01",
                "scene_key": scene,
                "scene_name": "Sala TV - Porao Adaptativo" if scene == "basement_intro" else "Porao Adaptativo",
                "phase": "preparation" if scene == "basement_intro" else "exposure",
                "target_scene_key": target,
            },
        }

    def measure(self):
        result = self.client.post(self.root + "/heart-rate", json={"measurements": [{"bpm": 70}]})
        self.assertEqual(result.status_code, 201, result.json)

    def test_two_scenes_transitions_and_continuous_collection_use_one_session(self):
        self.assertGreater(self.session_id, 4)
        catalog = self.client.get("/maps/spider_basement_01/scenes").json["scenes"]
        self.assertEqual([item["scene_key"] for item in catalog], ["basement_intro", "basement"])
        self.assertEqual([item["stage_order"] for item in catalog], [1, 2])
        for event_type, scene, target in (
            ("scene_entered", "basement_intro", None),
            ("scene_exited", "basement_intro", None),
            ("scene_transition", "basement_intro", "basement"),
            ("scene_entered", "basement", None),
            ("scene_exited", "basement", None),
            ("scene_transition", "basement", "basement_intro"),
            ("scene_entered", "basement_intro", None),
        ):
            self.measure()
            payload = self.payload(event_type, scene, target)
            result = self.client.post(self.root + "/game-events", json=payload)
            self.assertEqual(result.status_code, 201, result.json)
            self.assertIsNotNone(result.json["scene_id"])
            self.assertEqual(result.json["session_id"], self.session_id)
            self.assertEqual(self.client.post(self.root + "/game-events", json=payload).status_code, 200)
        self.assertEqual(GameEvent.query.count(), 7)
        self.assertEqual(HeartRate.query.filter_by(session_id=self.session_id).count(), 7)
        stored = db.session.get(Session, self.session_id)
        self.assertIsNone(stored.ended_at)
        self.assertEqual(stored.section, 4)
        self.assertEqual(Session.query.filter_by(user_id=stored.user_id).count(), 4)

    def test_wrong_map_scene_and_transition_are_rejected_without_events(self):
        wrong_map = self.payload("scene_entered")
        wrong_map["data"]["map_id"] = "spider_maze_01"
        invalid = [
            wrong_map,
            self.payload("scene_entered", "unknown"),
            self.payload("scene_transition", target="unknown"),
            self.payload("scene_transition", target="basement_intro"),
        ]
        bad_type = self.payload("scene_entered")
        bad_type["data"]["scene_key"] = []
        invalid.append(bad_type)
        for payload in invalid:
            response = self.client.post(self.root + "/game-events", json=payload)
            self.assertIn(response.status_code, (400, 409))
        self.assertEqual(GameEvent.query.count(), 0)

    def test_generic_events_still_work_and_ids_cannot_change_payload(self):
        payload = self.payload("lanterna_agarrada")
        payload["data"] = {"item": "lanterna"}
        result = self.client.post(self.root + "/game-events", json=payload)
        self.assertEqual(result.status_code, 201)
        self.assertIsNone(result.json["scene_id"])
        payload["data"]["item"] = "different"
        self.assertEqual(self.client.post(self.root + "/game-events", json=payload).status_code, 409)
        self.assertEqual(GameEvent.query.count(), 1)
