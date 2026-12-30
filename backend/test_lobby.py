import unittest
from unittest.mock import patch

from app import create_app
from app.extensions import db
from config.config import Config
from models.heart_rate import HeartRate
from models.map import Map
from models.phobia import Phobia
from models.session import Session
from models.user import User


class LobbyTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
            self.app = create_app()
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()
        phobia = Phobia(name="Aracnofobia")
        user = User(name="Lobby test", age=25, phobia=phobia)
        db.session.add_all([user, User(name="Lobby test", age=26, phobia=phobia),
            User(name="Other phobia", age=30, phobia=Phobia(name="Acrofobia"))])
        db.session.commit()
        self.user = user
        self.path = f"/lobby/users/{user.id}/active-session"

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def open(self, section):
        # O ID evita a ambiguidade proposital dos nomes no fixture.
        map_record = Map.protocol()[section - 1]
        session = Session(user_id=self.user.id, section=section,
            map_id=map_record.id, map_name=map_record.map_key)
        db.session.add(session)
        db.session.commit()
        return session

    def test_participants_have_stable_ids_and_only_minimal_fields(self):
        users = self.client.get("/lobby/users").json["users"]
        self.assertEqual(len(users), 2)
        self.assertNotEqual(users[0]["user_id"], users[1]["user_id"])
        self.assertEqual(set(users[0]), {"user_id", "user_name"})
        self.assertEqual(self.client.get("/lobby/users/999/active-session").status_code, 404)

    def test_reading_without_active_session_never_opens_collection(self):
        for _ in range(2):
            response = self.client.get(self.path)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json["collection_allowed"])
            self.assertEqual(response.json["status"], "waiting_for_app")
        self.assertEqual(Session.query.count(), 0)

    def test_all_four_maps_and_finished_session_revocation(self):
        scenes = ["Bancada de Puzzles", "mapa_novo_2", "Quarto à Noite", "Sala TV - Porao Adaptativo"]
        for section, scene in enumerate(scenes, 1):
            session = self.open(section)
            response = self.client.get(self.path).json
            self.assertTrue(response["collection_allowed"])
            self.assertEqual(response["session_id"], session.id)
            self.assertEqual(response["entry_scene"], scene)
            self.assertEqual(response["user_id"], self.user.id)
            measurements = self.client.post(f"/sessions/{session.id}/heart-rate",
                json={"measurements": [{"bpm": 70}]})
            self.assertEqual(measurements.status_code, 201)
            self.client.post(f"/sessions/{session.id}/finish")
            self.assertFalse(self.client.get(self.path).json["collection_allowed"])
        self.assertEqual(self.client.get(self.path).json["status"], "protocol_completed")
        self.assertEqual(Session.query.count(), 4)
        self.assertEqual(HeartRate.query.count(), 4)

    def test_invalid_or_changed_protocol_is_not_authorized(self):
        session = self.open(1)
        session.map_name = "spider_basement_01"
        db.session.commit()
        response = self.client.get(self.path)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.json["collection_allowed"])


if __name__ == "__main__":
    unittest.main()
