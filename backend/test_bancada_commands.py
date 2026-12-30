import json
import unittest
from unittest.mock import patch
from app import create_app
from app.extensions import db
from config.config import Config
from models.user import User
from models.phobia import Phobia
from models.adaptation_decision import AdaptationDecision

class BancadaCommandFlowTests(unittest.TestCase):
    def test_increase_reconnect_ack_reduce_and_maintain(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
            app=create_app()
        with app.app_context():
            db.session.add(User(name="synthetic-bancada",age=25,phobia=Phobia(name="Aracnofobia")))
            db.session.commit()
        client=app.test_client()
        response=client.post("/sessions",json={"user_name":"synthetic-bancada","section":1})
        self.assertEqual(response.status_code,201,response.json)
        root=f"/sessions/{response.json['session_id']}"
        def samples(bpm,count):
            result=client.post(root+"/heart-rate",json={"measurements":[{"bpm":bpm}]*count})
            self.assertEqual(result.status_code,201,result.json)
            return result.json["agents"]
        samples(70,30)
        first=samples(70,5)["adaptation_command"]
        self.assertEqual(first["parameters"],{"count":5,"scale_multiplier":1,"minimum_player_distance_m":0,"movement_speed_mps":.075})
        self.assertEqual(first["intensity_level"],2)
        # Reconectar antes do ACK deve reenviar o mesmo comando, não criar outro.
        for _ in range(2):
            stream=client.get(root+"/events",buffered=False)
            try:
                frames=iter(stream.response);next(frames)
                frame=next(frames).decode()
                payload=json.loads(next(line[6:] for line in frame.splitlines() if line.startswith("data: ")))
                self.assertEqual(payload["data"],first)
            finally: stream.close()
        self.assertEqual(samples(70,5)["status"],"awaiting_ack")
        def ack(command):
            result=client.post(root+f"/decisions/{command['decision_id']}/ack",json={"outcome":"applied","applied_intensity":command["intensity_level"]})
            self.assertEqual(result.status_code,200,result.json)
        ack(first)
        second=samples(100,5)["adaptation_command"]
        self.assertEqual(second["parameters"]["count"],4)
        self.assertEqual(second["intensity_level"],1)
        ack(second)
        maintained=samples(80,5)
        self.assertEqual(maintained["adaptation"]["action"],"maintain")
        self.assertIsNone(maintained.get("adaptation_command"))
        with app.app_context():
            self.assertEqual(AdaptationDecision.query.count(),3)
            db.session.remove(); db.drop_all(); db.engine.dispose()

