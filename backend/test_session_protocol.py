import os
import unittest
from datetime import datetime
from unittest.mock import patch

from app import create_app
from app.extensions import db
from config.config import Config
from models.heart_rate import HeartRate
from models.map import Map
from models.phobia import Phobia
from models.session import Session
from models.user import User


MAPS = ["spider_basement_01", "spider_greenhouse_01", "spider_maze_01", "spider_night_room_01"]


class SessionProtocolTests(unittest.TestCase):
    def setUp(self):
        # Esta ordem é só um fixture. O protocolo real vem do pesquisador.
        with patch.dict(os.environ, {"SESSION_MAP_ORDER": __import__("json").dumps(MAPS)}):
            with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
                self.app = create_app()
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        self.configure_protocol(MAPS)
        phobia = Phobia(name="Aracnofobia")
        db.session.add_all([User(name="Pedro", age=25, phobia=phobia),
                            User(name="Maria", age=26, phobia=phobia)])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def configure_protocol(self, maps):
        for item in Map.protocol():
            item.session_number = None
        db.session.flush()
        for number, key in enumerate(maps, start=1):
            item = Map.query.filter_by(map_key=key).first()
            if item is None:
                item = Map(map_key=key, name=key)
                db.session.add(item)
            item.session_number = number
        db.session.commit()

    def open(self, name, section, **extra):
        return self.client.post("/sessions", json={"user_name": name, "section": section, **extra})

    def test_four_sessions_in_order_resume_and_completion(self):
        response = self.open("Pedro", 2)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json["expected_section"], 1)
        self.assertEqual(Session.query.count(), 0)

        ids = []
        for section, map_id in enumerate(MAPS, start=1):
            response = self.open("Pedro", section)
            self.assertEqual(response.status_code, 201, response.json)
            opened = response.json
            self.assertTrue(opened["collection_allowed"])
            self.assertEqual(opened["section"], section)
            self.assertEqual(opened["map_id"], map_id)
            ids.append(opened["session_id"])
            resumed = self.open("Pedro", section)
            self.assertEqual(resumed.status_code, 200, resumed.json)
            self.assertEqual(resumed.json["session_id"], ids[-1])
            if section < 4:
                skipped = self.open("Pedro", section + 1)
                self.assertEqual(skipped.status_code, 409)
                self.assertEqual(skipped.json["expected_section"], section)
            root = f"/sessions/{ids[-1]}"
            collected = self.client.post(root + "/heart-rate", json={"measurements": [{"bpm": 70}]})
            self.assertEqual(collected.status_code, 201, collected.json)
            self.assertEqual(self.client.post(root + "/finish").status_code, 200)
            rejected = self.open("Pedro", section)
            self.assertEqual(rejected.status_code, 409)
            self.assertFalse(rejected.json["collection_allowed"])
            self.assertEqual(Session.query.count(), section)
            self.assertEqual(self.client.post(root + "/heart-rate", json={
                "measurements": [{"bpm": 70}]
            }).status_code, 400)

        self.assertEqual(len(set(ids)), 4)
        self.assertEqual(Session.query.count(), 4)
        maria = self.open("Maria", 1)
        self.assertEqual(maria.status_code, 201)
        self.assertEqual(maria.json["section"], 1)
        self.assertNotEqual(maria.json["session_id"], ids[0])

    def test_invalid_payloads_and_unknown_user(self):
        for section in (None, True, False, "2", 2.0, 0, 5, [], {}):
            with self.subTest(section=section):
                response = self.open("Pedro", section)
                self.assertEqual(response.status_code, 400, response.json)
        for name in (None, "", "  ", 42):
            self.assertEqual(self.open(name, 1).status_code, 400)
        self.assertEqual(self.open("Ausente", 1).status_code, 404)
        self.assertEqual(self.open("Pedro", 1, map_id=MAPS[1]).status_code, 400)
        self.assertEqual(self.open("Pedro", 1, map_name=MAPS[1]).status_code, 400)
        self.assertEqual(Session.query.count(), 0)
        self.assertEqual(self.open("  Pedro  ", 1).status_code, 201)

    def test_ambiguous_participant_name_does_not_choose_a_person(self):
        original = User.query.filter_by(name="Pedro").first()
        db.session.add(User(name="Pedro", age=30, phobia_id=original.phobia_id))
        db.session.commit()
        response = self.open("Pedro", 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json["error_code"], "ambiguous_user")
        self.assertEqual(Session.query.count(), 0)

    def test_invalid_legacy_history_cannot_open_or_collect(self):
        pedro = User.query.filter_by(name="Pedro").first()
        bad = Session(user_id=pedro.id, section=2, map_name=MAPS[1])
        db.session.add(bad)
        db.session.commit()
        response = self.open("Pedro", 2)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json["error_code"], "invalid_history")
        collected = self.client.post(f"/sessions/{bad.id}/heart-rate", json={
            "measurements": [{"bpm": 70}]
        })
        self.assertEqual(collected.status_code, 409)
        self.assertEqual(HeartRate.query.count(), 0)
        self.assertEqual(Session.query.count(), 1)

    def test_changed_map_order_cannot_silently_resume_an_open_session(self):
        opened = self.open("Pedro", 1).json
        self.configure_protocol(list(reversed(MAPS)))
        response = self.open("Pedro", 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(db.session.get(Session, opened["session_id"]).map_name, MAPS[0])

    def test_completed_session_precedes_open_next_session(self):
        first = self.open("Pedro", 1).json["session_id"]
        self.client.post(f"/sessions/{first}/finish")
        second = self.open("Pedro", 2).json["session_id"]
        rejected = self.open("Pedro", 1)
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.json["expected_section"], 2)
        self.assertEqual(self.open("Maria", 2).status_code, 409)
        self.assertEqual(Session.query.count(), 2)
        self.assertEqual(self.open("Pedro", 2).json["session_id"], second)

    def test_missing_protocol_blocks_authorization_without_creating_session(self):
        self.configure_protocol([])
        response = self.open("Pedro", 1)
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.json["collection_allowed"])
        self.assertEqual(Session.query.count(), 0)

    def test_default_order_is_saved_for_each_participant_session(self):
        import json
        expected = ["spider_puzzles_01", "spider_maze_01",
                    "spider_night_room_01", "spider_basement_01"]
        with patch.dict(os.environ):
            os.environ.pop("SESSION_MAP_ORDER", None)
            with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
                app = create_app()
        with app.app_context():
            self.assertEqual([item.map_key for item in Map.protocol()], expected)
            db.session.add(User(name="Novo", age=25, phobia=Phobia(name="Aracnofobia")))
            db.session.commit()
            client = app.test_client()
            for section, map_id in enumerate(expected, start=1):
                response = client.post("/sessions", json={"user_name": "Novo", "section": section})
                self.assertEqual(response.status_code, 201, response.json)
                self.assertTrue(response.json["collection_allowed"])
                stored = db.session.get(Session, response.json["session_id"])
                self.assertEqual((stored.section, stored.map_name), (section, map_id))
                self.assertEqual(stored.map_id, stored.map.id)
                self.assertEqual(stored.map.map_key, map_id)
                client.post(f"/sessions/{stored.id}/finish")
            db.session.remove()
            db.engine.dispose()

    def test_relational_session_supports_two_decisions_and_reconnect_before_ack(self):
        import json
        from models.adaptation_cycle import AdaptationCycle

        opened = self.open("Pedro", 1).json
        root = f"/sessions/{opened['session_id']}"

        def samples(bpm, count):
            result = self.client.post(root + "/heart-rate", json={
                "measurements": [{"bpm": bpm}] * count,
            })
            self.assertEqual(result.status_code, 201, result.json)
            return result.json["agents"]

        samples(70, 30)
        first = samples(100, 5)["adaptation_command"]
        self.assertEqual(first["map_id"], MAPS[0])
        self.assertEqual(first["parameters"]["count"], 2)
        for reconnect in (False, True):
            headers = {"Last-Event-ID": str(first["decision_id"])} if reconnect else {}
            stream = self.client.get(root + "/events", headers=headers, buffered=False)
            try:
                frames = iter(stream.response)
                next(frames)
                payload = next(frames).decode()
                event = json.loads(next(line[6:] for line in payload.splitlines()
                                        if line.startswith("data: ")))
                self.assertEqual(event["data"], first)
            finally:
                stream.close()
        self.assertEqual(samples(70, 5)["status"], "awaiting_ack")
        ack = {"outcome": "applied", "applied_intensity": 0}
        self.assertEqual(self.client.post(root + f"/decisions/{first['decision_id']}/ack", json=ack).status_code, 200)
        second = samples(70, 5)["adaptation_command"]
        self.assertGreater(second["sequence"], first["sequence"])
        self.assertEqual(second["parameters"]["count"], 3)
        self.assertEqual(self.client.post(root + f"/decisions/{second['decision_id']}/ack", json={
            "outcome": "applied", "applied_intensity": 1,
        }).status_code, 200)
        stored = db.session.get(Session, opened["session_id"])
        self.assertEqual(stored.map_id, opened["map_record_id"])
        self.assertEqual(stored.map.map_key, first["map_id"])

    def test_maps_endpoint_and_protocol_are_driven_by_database(self):
        response = self.client.get("/maps")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["map_id"] for item in response.json["maps"]], MAPS)
        self.configure_protocol([MAPS[2], MAPS[0], MAPS[3], MAPS[1]])
        response = self.open("Pedro", 1)
        self.assertEqual(response.json["map_id"], MAPS[2])
        self.assertIsNotNone(response.json["map_record_id"])
        session_id = response.json["session_id"]
        details = self.client.get(f"/sessions/{session_id}").json
        self.assertEqual(details["map_record_id"], response.json["map_record_id"])



if __name__ == "__main__":
    unittest.main()
