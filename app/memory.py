import json

from psycopg.types.json import Jsonb

from . import db
from .schemas import PreferencesPatch


def ensure_user(user_id: str) -> None:
    with db.conn() as c:
        c.execute("INSERT INTO users (id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id,))
        c.commit()


def get_prefs(user_id: str) -> dict:
    with db.conn() as c:
        row = c.execute("SELECT prefs FROM user_preferences WHERE user_id = %s", (user_id,)).fetchone()
    return row["prefs"] if row else {}


def update_prefs(user_id: str, patch: PreferencesPatch) -> dict:
    ensure_user(user_id)
    data = patch.model_dump(exclude_none=True)
    with db.conn() as c:
        row = c.execute(
            "INSERT INTO user_preferences (user_id, prefs) VALUES (%s, %s) "
            "ON CONFLICT (user_id) DO UPDATE SET prefs = user_preferences.prefs || EXCLUDED.prefs, updated_at = now() "
            "RETURNING prefs", (user_id, Jsonb(data))).fetchone()
        c.commit()
    return row["prefs"]


def prefs_for_prompt(prefs: dict) -> str:
    return json.dumps(prefs) if prefs else "none saved yet"


def load_history(conversation_id: str, limit: int = 20) -> list[dict]:
    """Short-term memory: the last N turns of this conversation."""
    with db.conn() as c:
        rows = c.execute("SELECT role, content FROM messages WHERE conversation_id = %s ORDER BY id DESC LIMIT %s",
                         (conversation_id, limit)).fetchall()
    msgs = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def start_or_get_conversation(user_id: str, conversation_id: str | None) -> str:
    ensure_user(user_id)
    with db.conn() as c:
        if conversation_id:
            row = c.execute("SELECT id FROM conversations WHERE id = %s AND user_id = %s",
                            (conversation_id, user_id)).fetchone()
            if row:
                return row["id"]
        row = c.execute("INSERT INTO conversations (user_id) VALUES (%s) RETURNING id", (user_id,)).fetchone()
        c.commit()
        return row["id"]


def save_messages(conversation_id: str, user_text: str, answer: str, tool_calls: list[dict]) -> None:
    with db.conn() as c:
        c.execute("INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'user', %s)",
                  (conversation_id, user_text))
        c.execute("INSERT INTO messages (conversation_id, role, content, tool_calls) VALUES (%s, 'assistant', %s, %s)",
                  (conversation_id, answer, Jsonb(tool_calls, dumps=lambda o: json.dumps(o, default=str))))
        c.commit()
