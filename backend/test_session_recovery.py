import unittest
from datetime import datetime
from unittest.mock import patch
from app import create_app
from app.extensions import db
from config.config import Config
from models.baseline_attempt import BaselineAttempt, BaselineSample
from models.game_event import GameEvent
from models.heart_rate import HeartRate
from models.session import Session
from models.session_closure import SessionClosure, MeasurementBatch
from models.user import User
from services.session_recovery import recover_pre_exposure_session


class SessionRecoveryTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI='sqlite:///:memory:', AGENT_TRANSPORT='inline', BASELINE_PROTOCOL_ENABLED=True):
            self.app = create_app()
        self.context = self.app.app_context(); self.context.push()
        self.client = self.app.test_client()
        self.client.post('/participants', json={'name': 'Recovery test', 'age': 25})
        self.sid = self.client.post('/sessions', json={'user_name': 'Recovery test', 'section': 1}).json['session_id']
        self.uid = User.query.first().id
        self.root = f'/sessions/{self.sid}'
        self.client.post(self.root+'/heart-rate', json={'batch_id': 'saved', 'measurements': [{'bpm': 70}]})
        self.attempt = BaselineAttempt.latest(self.sid)
        db.session.add(BaselineSample(attempt_id=self.attempt.id, heart_rate_id=HeartRate.query.first().id, received_at=datetime.utcnow()))
        now = datetime.utcnow()
        db.session.add(GameEvent(session_id=self.sid, event_id='old', event_type='test_saved', occurred_at=now, received_at=now, data={'saved': True}))
        db.session.commit()
        self.client.post(self.root+'/closure', json={'source': 'app', 'ready': False})

    def tearDown(self):
        db.session.remove(); db.engine.dispose(); self.context.pop()

    def recover(self, **options):
        return recover_pre_exposure_session(self.sid, 'Recovery test', 1, 'operator-recovery-1', 'Repetir preparação interrompida a pedido do pesquisador', **options)

    def test_closing_session_cannot_be_reauthorized_but_last_batch_can_drain(self):
        response = self.client.post('/sessions', json={'user_name': 'Recovery test', 'section': 1})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json['error_code'], 'session_closing')
        self.assertFalse(response.json['collection_allowed'])
        self.assertEqual(self.client.get(f'/lobby/users/{self.uid}/active-session').json['status'], 'closing')
        self.assertEqual(self.client.post(self.root+'/heart-rate', json={'batch_id': 'last', 'measurements': [{'bpm': 71}]}).status_code, 201)

    def test_dry_run_and_recovery_preserve_history_and_repeat_is_idempotent(self):
        counts = (HeartRate.query.count(), MeasurementBatch.query.count(), BaselineSample.query.count())
        old_attempt = self.attempt.id
        old_closure = db.session.get(SessionClosure, self.sid).requested_at.isoformat()
        self.assertTrue(self.recover()['dry_run'])
        self.assertIsNotNone(db.session.get(SessionClosure, self.sid))
        self.assertEqual(BaselineAttempt.query.count(), 1)
        result = self.recover(apply=True)
        self.assertTrue(result['applied'])
        self.assertIsNone(db.session.get(Session, self.sid).ended_at)
        self.assertIsNone(db.session.get(SessionClosure, self.sid))
        self.assertEqual((HeartRate.query.count(), MeasurementBatch.query.count(), BaselineSample.query.count()), counts)
        self.assertEqual(db.session.get(BaselineAttempt, old_attempt).status, 'interrupted')
        self.assertEqual(BaselineAttempt.query.count(), 2)
        self.assertEqual(BaselineAttempt.latest(self.sid).status, 'pending')
        self.assertFalse(self.client.get(self.root+'/baseline').json['exposure_allowed'])
        audit = GameEvent.query.filter_by(event_type='session_recovered_before_exposure').one()
        self.assertEqual(audit.data['previous_closure']['requested_at'], old_closure)
        self.assertEqual(GameEvent.query.filter_by(event_id='old').count(), 1)
        self.assertTrue(self.recover(apply=True)['already_applied'])
        self.assertEqual(BaselineAttempt.query.count(), 2)
        resumed = self.client.post('/sessions', json={'user_name': 'Recovery test', 'section': 1})
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(resumed.json['session_id'], self.sid)
        self.assertTrue(self.client.get(f'/lobby/users/{self.uid}/active-session').json['collection_allowed'])
        self.assertEqual(self.client.post('/sessions', json={'user_name': 'Recovery test', 'section': 2}).status_code, 409)

    def test_reject_completed_exposed_and_wrong_identity(self):
        with self.assertRaises(ValueError):
            recover_pre_exposure_session(self.sid, 'Recovery test', 2, 'wrong', 'Reason', apply=True)
        self.attempt.exposed_at = datetime.utcnow(); db.session.commit()
        with self.assertRaises(ValueError): self.recover(apply=True)
        self.attempt.exposed_at = None
        db.session.get(Session, self.sid).ended_at = datetime.utcnow(); db.session.commit()
        with self.assertRaises(ValueError): self.recover(apply=True)
        self.assertIsNotNone(db.session.get(SessionClosure, self.sid))

    def test_admin_cli_dry_run(self):
        result = self.app.test_cli_runner().invoke(args=['recover-pre-exposure-session', '--session-id', str(self.sid), '--user-name', 'Recovery test', '--section', '1', '--operation-id', 'cli-test', '--reason', 'Test'])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('"dry_run": true', result.output)
        self.assertIsNotNone(db.session.get(SessionClosure, self.sid))

if __name__ == '__main__': unittest.main()
