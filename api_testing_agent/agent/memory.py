import json
import os

MEMORY_DIR = "./memory_cache"
os.makedirs(MEMORY_DIR, exist_ok=True)

def _get_path(session_id: str):
    return os.path.join(MEMORY_DIR, f"{session_id}.json")

def save_session(session_id: str, messages: list):
    with open(_get_path(session_id), "w", encoding="utf-8") as f:
        json.dump(messages, f)

def load_session(session_id: str) -> list:
    path = _get_path(session_id)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def clear_session(session_id: str):
    path = _get_path(session_id)
    if os.path.exists(path):
        os.remove(path)

def list_user_sessions(user_id: str) -> list:
    pass
