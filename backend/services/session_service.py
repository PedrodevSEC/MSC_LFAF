from app.extensions import db
from models.session import Session
from models.map import Map
from models.user import User
from models.session_closure import SessionClosure
from services import baseline_service


class SessionStartConflict(Exception):
    def __init__(self, message, code="session_conflict", expected_section=None):
        super().__init__(message)
        self.code = code
        self.expected_section = expected_section


class SessionProtocolUnavailable(Exception):
    pass


class SessionService:
    @staticmethod
    def require_protocol():
        protocol = Map.protocol()
        if [item.session_number for item in protocol] != [1, 2, 3, 4]:
            raise SessionProtocolUnavailable(
                "The maps table must define one map for each session from 1 to 4."
            )
        return protocol

    @staticmethod
    def progress(user_id, protocol):
        history = (Session.query.filter_by(user_id=user_id)
                   .order_by(Session.section, Session.id).populate_existing().all())
        if len(history) > 4:
            raise SessionStartConflict("The existing history needs review.", "invalid_history")

        active = None
        for expected, session in enumerate(history, start=1):
            if (session.section != expected
                    or session.map_name != protocol[expected - 1].map_key
                    or session.map_id != protocol[expected - 1].id):
                raise SessionStartConflict(
                    "The existing history does not match the configured protocol.",
                    "invalid_history",
                )
            if session.ended_at is None:
                if active is not None or expected != len(history):
                    raise SessionStartConflict(
                        "The existing history contains overlapping sessions.", "invalid_history"
                    )
                active = session

        next_section = active.section if active else len(history) + 1
        return history, active, next_section if next_section <= 4 else None

    @staticmethod
    def create_session(user_name, section):
        protocol = SessionService.require_protocol()
        # Um bloqueio por participante serializa pedidos repetidos do aplicativo.
        users = (User.query.filter_by(name=user_name).order_by(User.id)
                 .limit(2).with_for_update().all())
        if not users:
            raise ValueError(f"Usuário '{user_name}' não encontrado.")
        if len(users) > 1:
            raise SessionStartConflict(
                "More than one participant has this name. Resolve the registration first.",
                "ambiguous_user",
            )
        user = users[0]
        history, active, expected = SessionService.progress(user.id, protocol)
        if any(item.section == section and item.ended_at is not None for item in history):
            raise SessionStartConflict(
                "This session has already been completed.", "session_completed", expected
            )
        if expected is None:
            raise SessionStartConflict("The four sessions have been completed.", "protocol_completed")
        if section != expected:
            raise SessionStartConflict(
                "Complete the sessions in order from 1 to 4.", "session_out_of_order", expected
            )
        if active:
            # Retomar a coleta não pode contradizer o bloqueio visto no lobby.
            # Os últimos lotes ainda podem ser drenados pela rota de batimentos.
            if db.session.get(SessionClosure, active.id) is not None:
                raise SessionStartConflict(
                    "A sessão está em encerramento pendente. Não é possível reiniciar a coleta.",
                    "session_closing", active.section,
                )
            baseline_service.seed(active.id)
            db.session.commit()
            return active, False

        selected_map = protocol[section - 1]
        session = Session(user_id=user.id, section=section,
                          map_name=selected_map.map_key, map_id=selected_map.id)
        db.session.add(session)
        db.session.flush()
        baseline_service.seed(session.id)
        db.session.commit()
        return session, True

    @staticmethod
    def validate_collection(session):
        protocol = SessionService.require_protocol()
        _, active, expected = SessionService.progress(session.user_id, protocol)
        if active is None or active.id != session.id:
            raise SessionStartConflict(
                "Collection is not allowed for this session.", "collection_not_allowed", expected
            )

    @staticmethod
    def lock_session(session_id):
        return Session.query.filter_by(id=session_id).with_for_update().populate_existing().first()

    @staticmethod
    def get_session(session_id):
        return db.session.get(Session, session_id)

    @staticmethod
    def finish_session(session):
        session.ended_at = db.func.now()
        db.session.commit()
        return session
