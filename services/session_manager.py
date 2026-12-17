import uuid
import time
import threading
from config import Config

_sessions: dict[str, dict] = {}
_lock = threading.Lock()


def create_session() -> str:
    session_id = str(uuid.uuid4())
    with _lock:
        _sessions[session_id] = {
            'id': session_id,
            'created_at': time.time(),
            'last_active': time.time(),
            'messages': [],
            'subject': '',
            'grade': 'Form 4',
            'language': 'English',
            'curriculum': 'ZIMSEC',
        }
    return session_id


def get_session(session_id: str) -> dict | None:
    with _lock:
        session = _sessions.get(session_id)
        if session:
            session['last_active'] = time.time()
        return dict(session) if session else None


def update_session(session_id: str, updates: dict):
    with _lock:
        if session_id in _sessions:
            _sessions[session_id].update(updates)
            _sessions[session_id]['last_active'] = time.time()


def append_exchange(session_id: str, user_message: str, assistant_message: str):
    with _lock:
        if session_id not in _sessions:
            return
        msgs = _sessions[session_id]['messages']
        msgs.append({'role': 'user', 'content': user_message})
        msgs.append({'role': 'assistant', 'content': assistant_message})
        _sessions[session_id]['last_active'] = time.time()


def get_history(session_id: str) -> list[dict]:
    with _lock:
        session = _sessions.get(session_id, {})
        return list(session.get('messages', []))


def clear_session(session_id: str):
    with _lock:
        if session_id in _sessions:
            session = _sessions[session_id]
            session['messages'] = []
            session['last_active'] = time.time()


def purge_expired():
    cutoff = time.time() - Config.SESSION_TIMEOUT_HOURS * 3600
    with _lock:
        expired = [sid for sid, s in _sessions.items() if s['last_active'] < cutoff]
        for sid in expired:
            del _sessions[sid]
    return len(expired)
