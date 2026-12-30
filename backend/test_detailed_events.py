import copy
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import patch
from app import create_app
from app.extensions import db
from config.config import Config
from models.session import Session
from models.game_event import GameEvent

class DetailedEventTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
            self.app=create_app()
        self.context=self.app.app_context();self.context.push();self.client=self.app.test_client()
        self.ids=[]
        for name in ("synthetic-event-a","synthetic-event-b"):
            self.client.post("/participants",json={"name":name,"age":25})
            response=self.client.post("/sessions",json={"user_name":name,"section":1})
            self.ids.append(response.json["session_id"])
        self.sid=self.ids[0];self.root=f"/sessions/{self.sid}/game-events"
    def tearDown(self):
        db.session.remove();db.engine.dispose();self.context.pop()
    def event(self):
        identifier=uuid4().hex;now=datetime.now(timezone.utc).isoformat()
        return {"event_id":identifier,"event_type":"primeiro_encaixe","occurred_at":now,"data":{
            "schema_version":1,"event_id":identifier,"event_type":"primeiro_encaixe","timestamp_utc":now,
            "session_id":self.sid,"map_id":"spider_puzzles_01","scene_name":"Bancada de Puzzles",
            "phase":"exposure","run_id":uuid4().hex,"elapsed_seconds":1.2,"object_id":"peca_1","command_id":"","details_json":"{}"}}
    def test_lost_receipt_replay_and_payload_conflict(self):
        event=self.event()
        self.assertEqual(self.client.post(self.root,json=event).status_code,201)
        for _ in range(3): self.assertEqual(self.client.post(self.root,json=event).status_code,200)
        changed=copy.deepcopy(event);changed["data"]["object_id"]="peca_2"
        self.assertEqual(self.client.post(self.root,json=changed).status_code,409)
        self.assertEqual(GameEvent.query.count(),1)
    def test_wrong_session_map_scene_phase_and_envelope_are_rejected(self):
        event=self.event()
        self.assertEqual(self.client.post(f"/sessions/{self.ids[1]}/game-events",json=event).status_code,409)
        for field,value in [("map_id","spider_maze_01"),("scene_name","Porao Adaptativo"),("phase","baseline"),("event_id",uuid4().hex),("event_type","outro")]:
            changed=copy.deepcopy(event);changed["data"][field]=value
            self.assertEqual(self.client.post(self.root,json=changed).status_code,409,field)
        self.assertEqual(GameEvent.query.count(),0)
    def test_capture_before_close_can_arrive_later_without_reopening(self):
        event=self.event()
        result=self.client.post(f"/sessions/{self.sid}/finish")
        self.assertEqual(result.status_code,200,result.json)
        ended=db.session.get(Session,self.sid).ended_at
        self.assertEqual(self.client.post(self.root,json=event).status_code,201)
        self.assertEqual(self.client.post(self.root,json=event).status_code,200)
        self.assertEqual(db.session.get(Session,self.sid).ended_at,ended)
        future=self.event();future["occurred_at"]=(ended+timedelta(seconds=10)).replace(tzinfo=timezone.utc).isoformat()
        future["data"]["timestamp_utc"]=future["occurred_at"]
        self.assertEqual(self.client.post(self.root,json=future).status_code,409)
        self.assertEqual(GameEvent.query.count(),1)
    def test_baseline_scene_and_elapsed_validation(self):
        event=self.event();event["data"].update(scene_name="Baseline Fisiologico",phase="baseline")
        self.assertEqual(self.client.post(self.root,json=event).status_code,201)
        for value in (-1,True,"1"):
            event=self.event();event["data"]["elapsed_seconds"]=value
            self.assertEqual(self.client.post(self.root,json=event).status_code,400)
    def test_basement_two_scenes_share_session_and_validate_phase(self):
        for section in (1,2,3):
            self.client.post(f"/sessions/{self.sid}/finish")
            response=self.client.post("/sessions",json={"user_name":"synthetic-event-a","section":section+1})
            self.sid=response.json["session_id"]
        self.root=f"/sessions/{self.sid}/game-events"
        for scene,phase in [("Sala TV - Porao Adaptativo","preparation"),("Porao Adaptativo","exposure")]:
            event=self.event();event["data"].update(map_id="spider_basement_01",scene_name=scene,phase=phase)
            self.assertEqual(self.client.post(self.root,json=event).status_code,201)
        self.assertEqual(GameEvent.query.filter_by(session_id=self.sid).count(),2)
