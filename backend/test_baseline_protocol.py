import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from app import create_app
from app.extensions import db
from config.config import Config
from models.session import Session
from models.baseline_attempt import BaselineAttempt
from models.adaptation_decision import AdaptationDecision
from services.agent_service import AgentService


class BaselineProtocolTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",AGENT_TRANSPORT="inline",
                BASELINE_PROTOCOL_ENABLED=True,BASELINE_DURATION_SECONDS=90,BASELINE_MIN_SAMPLES=30,BASELINE_MAX_GAP_SECONDS=10):
            self.app=create_app()
        self.context=self.app.app_context();self.context.push();self.client=self.app.test_client()
        self.client.post('/participants',json={'name':'Baseline test','age':25})
        self.t0=datetime(2030,1,1,12)
        self.section=0;self.batch_counter=0
        self.open()

    def tearDown(self):
        db.session.remove();db.engine.dispose();self.context.pop()

    def open(self):
        self.section+=1
        response=self.client.post('/sessions',json={'user_name':'Baseline test','section':self.section})
        self.assertEqual(response.status_code,201,response.json)
        self.sid=response.json['session_id'];self.root=f'/sessions/{self.sid}'

    def at(self,seconds):
        return patch('services.baseline_service.utcnow',return_value=self.t0+timedelta(seconds=seconds))

    def samples(self,seconds,captures,bpm=70):
        self.batch_counter+=1
        with self.at(seconds):
            result=self.client.post(self.root+'/heart-rate',json={'batch_id':f'b-{self.sid}-{self.batch_counter}',
                'measurements':[{'bpm':bpm,'timestamp':(self.t0+timedelta(seconds=i)).isoformat()+'Z'} for i in captures]})
        self.assertIn(result.status_code,(200,201),result.json)

    def begin(self,key='attempt-a'):
        self.samples(-1,[-1])
        with self.at(0):
            result=self.client.post(self.root+'/baseline/start',json={'attempt_id':key})
        self.assertEqual(result.status_code,200,result.json)

    def test_duration_quality_gate_and_agents_exclude_preparation_and_waiting(self):
        self.samples(-1,range(-61,-1))
        self.assertIsNone(db.session.get(Session,self.sid).baseline_bpm)
        self.begin()
        with self.at(1):
            self.assertEqual(self.client.post(self.root+'/baseline/exposure',json={'attempt_id':'attempt-a'}).status_code,409)
        for i in range(0,90,10): self.samples(i+9,range(i,i+10))
        with self.at(89):
            self.assertEqual(self.client.post(self.root+'/baseline/complete',json={'attempt_id':'attempt-a'}).json['error'],'window_incomplete')
        with self.at(90):
            response=self.client.post(self.root+'/baseline/complete',json={'attempt_id':'attempt-a'})
            self.assertEqual(response.json['status'],'valid')
            self.assertEqual(response.json['sample_count'],90)
        self.samples(91,[91],bpm=140)
        session=db.session.get(Session,self.sid)
        self.assertEqual(session.baseline_bpm,70)
        self.assertEqual(AdaptationDecision.query.count(),0)
        self.assertIsNone(AgentService().prepare_window(session)[0])
        with self.at(92):
            response=self.client.post(self.root+'/baseline/exposure',json={'attempt_id':'attempt-a'})
        self.assertEqual(response.json['status'],'exposure')
        for i in range(93,98): self.samples(i,[i])
        # A coleta em espera (140 BPM) não contaminou a referência nem a janela.
        self.assertEqual(session.baseline_bpm,70)

    def test_valid_reference_still_requires_recent_signal_to_enter_map(self):
        self.begin()
        for i in range(0,90,10): self.samples(i+9,range(i,i+10))
        with self.at(90):
            self.assertEqual(self.client.post(self.root+'/baseline/complete',json={'attempt_id':'attempt-a'}).status_code,200)
        with self.at(110):
            self.assertFalse(self.client.get(self.root+'/baseline').json['exposure_allowed'])
            self.assertEqual(self.client.post(self.root+'/baseline/exposure',json={'attempt_id':'attempt-a'}).status_code,409)
        self.samples(111,[111])
        with self.at(112):
            self.assertEqual(self.client.post(self.root+'/baseline/exposure',json={'attempt_id':'attempt-a'}).status_code,200)

    def test_each_session_has_its_own_pending_baseline(self):
        first=BaselineAttempt.latest(self.sid)
        self.client.post(self.root+'/closure',json={'source':'app','ready':True})
        self.client.post(self.root+'/closure',json={'source':'unity','ready':True})
        self.open()
        second=BaselineAttempt.latest(self.sid)
        self.assertNotEqual(first.session_id,second.session_id)
        self.assertEqual(second.status,'pending')
        self.assertIsNone(db.session.get(Session,self.sid).baseline_bpm)

    def test_missing_signal_gap_and_stale_attempt_never_release_exposure(self):
        with self.at(0):
            self.assertEqual(self.client.post(self.root+'/baseline/start',json={'attempt_id':'a'}).status_code,409)
        self.begin()
        self.samples(9,range(0,10))
        self.samples(39,range(30,40))
        self.samples(89,range(80,90))
        with self.at(101):
            result=self.client.post(self.root+'/baseline/complete',json={'attempt_id':'attempt-a'})
        self.assertEqual(result.json['status'],'interrupted')
        self.assertFalse(result.json['exposure_allowed'])
        self.samples(102,[102])
        with self.at(103):
            result=self.client.post(self.root+'/baseline/start',json={'attempt_id':'attempt-b'})
            self.assertEqual(result.status_code,200)
            self.assertEqual(self.client.post(self.root+'/baseline/exposure',json={'attempt_id':'attempt-a'}).status_code,409)

    def test_closure_during_baseline_invalidates_attempt_without_new_session(self):
        self.begin()
        self.client.post(self.root+'/closure',json={'source':'app','ready':False})
        self.assertEqual(BaselineAttempt.latest(self.sid).status,'interrupted')
        self.assertEqual(self.client.post(self.root+'/baseline/exposure',json={'attempt_id':'attempt-a'}).status_code,409)
        self.assertEqual(Session.query.count(),1)


if __name__=='__main__':unittest.main()
