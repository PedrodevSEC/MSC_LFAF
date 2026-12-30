import unittest
from unittest.mock import patch
from app import create_app
from app.extensions import db
from config.config import Config
from models.heart_rate import HeartRate
from models.session import Session
from models.user import User


class ClosureTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(Config, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", AGENT_TRANSPORT="inline", BASELINE_PROTOCOL_ENABLED=False):
            self.app = create_app()
        self.context = self.app.app_context(); self.context.push()
        self.client = self.app.test_client()
        self.assertEqual(self.client.post('/participants', json={'name': 'Full protocol', 'age': 25}).status_code, 201)

    def tearDown(self):
        db.session.remove(); db.engine.dispose(); self.context.pop()

    def open(self, section):
        response = self.client.post('/sessions', json={'user_name': 'Full protocol', 'section': section})
        self.assertIn(response.status_code, (200, 201), response.json)
        return response.json['session_id']

    def test_four_sessions_drain_both_sides_and_retry_without_duplicate_measurements(self):
        for section in range(1, 5):
            session_id = self.open(section)
            root = f'/sessions/{session_id}'
            body = {'batch_id': 'last-batch', 'measurements': [{'bpm': 70}, {'bpm': 71}]}
            self.assertEqual(self.client.post(root+'/closure', json={'source':'unity','ready':True}).status_code, 200)
            # A etapa seguinte continua bloqueada enquanto o celular drena a fila.
            if section < 4:
                self.assertEqual(self.client.post('/sessions', json={'user_name':'Full protocol','section':section+1}).status_code, 409)
            self.assertEqual(self.client.post(root+'/finish').status_code, 409)
            self.assertEqual(self.client.post(root+'/heart-rate', json=body).status_code, 201)
            self.assertEqual(self.client.post(root+'/heart-rate', json=body).status_code, 200)
            self.assertEqual(HeartRate.query.filter_by(session_id=session_id).count(), 2)
            changed = dict(body, measurements=[{'bpm': 99}])
            self.assertEqual(self.client.post(root+'/heart-rate', json=changed).status_code, 409)
            closed = self.client.post(root+'/closure', json={'source':'app','ready':True}).json
            self.assertTrue(closed['finished'])
            self.assertTrue(self.client.post(root+'/closure', json={'source':'app','ready':True}).json['finished'])
            self.assertEqual(self.client.post(root+'/heart-rate', json=body).status_code, 200)
            self.assertEqual(self.client.post(root+'/heart-rate', json={'measurements':[{'bpm':70}]}).status_code, 409)
        self.assertEqual(Session.query.count(), 4)
        self.assertEqual(HeartRate.query.count(), 8)

    def test_app_first_waits_for_unity_and_lobby_hides_closing_map(self):
        session = self.open(1); root=f'/sessions/{session}'
        response = self.client.post(root+'/closure',json={'source':'app','ready':True}).json
        self.assertFalse(response['finished'])
        user = User.query.first()
        lobby = self.client.get(f'/lobby/users/{user.id}/active-session').json
        self.assertEqual(lobby['status'], 'closing')
        self.assertFalse(lobby['collection_allowed'])
        response = self.client.post(root+'/closure',json={'source':'unity','ready':True}).json
        self.assertTrue(response['finished'])

    def test_registration_validation_and_invalid_closure_do_not_advance(self):
        self.assertEqual(self.client.post('/participants', json={'name':'Full protocol','age':25}).status_code, 409)
        self.assertEqual(self.client.post('/participants', json={'name':'New','age':True}).status_code, 400)
        session=self.open(1)
        self.assertEqual(self.client.post(f'/sessions/{session}/closure',json={'source':'app','ready':'true'}).status_code,400)
        self.assertFalse(self.client.get(f'/sessions/{session}/closure').json['closing'])


if __name__ == '__main__': unittest.main()
