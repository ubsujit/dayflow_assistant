import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional


def get_db_path() -> str:
    env_path = os.environ.get("DAYFLOW_DB_PATH")
    if env_path:
        return env_path
    # Vercel / serverless environments have read-only project dirs; use /tmp there
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return "/tmp/dayflow.db"
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(base_dir, "data")
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, "dayflow.db")


DB_PATH = get_db_path()


@contextmanager
def get_conn(db_path: Optional[str] = None):
    path = db_path or os.environ.get("DAYFLOW_DB_PATH") or DB_PATH
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                category TEXT NOT NULL DEFAULT 'office',
                priority TEXT NOT NULL DEFAULT 'medium',
                due_date TEXT,
                due_time TEXT,
                estimated_minutes INTEGER NOT NULL DEFAULT 30,
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'office',
                date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                location TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'personal',
                remind_at TEXT NOT NULL,
                notes TEXT DEFAULT '',
                dismissed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                actions_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            """
        )


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    if "completed" in d:
        d["completed"] = bool(d["completed"])
    if "dismissed" in d:
        d["dismissed"] = bool(d["dismissed"])
    return d


def list_tasks(
    category: Optional[str] = None,
    completed: Optional[bool] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM tasks WHERE 1=1"
    params: List[Any] = []
    if category in ("office", "personal"):
        query += " AND category = ?"
        params.append(category)
    if completed is not None:
        query += " AND completed = ?"
        params.append(1 if completed else 0)
    query += " ORDER BY completed ASC, CASE priority WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, COALESCE(due_date, '9999-99-99') ASC, id DESC"
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [row_to_dict(r) for r in rows]


def create_task(data: Dict[str, Any], db_path: Optional[str] = None) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (title, description, category, priority, due_date, due_time, estimated_minutes, completed, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                data["title"],
                data.get("description", ""),
                data.get("category", "office"),
                data.get("priority", "medium"),
                data.get("due_date"),
                data.get("due_time"),
                int(data.get("estimated_minutes", 30)),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)


def update_task(task_id: int, updates: Dict[str, Any], db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    allowed = {"title", "description", "category", "priority", "due_date", "due_time", "estimated_minutes", "completed"}
    fields = []
    params: List[Any] = []
    for k, v in updates.items():
        if k in allowed and v is not None:
            fields.append(f"{k} = ?")
            params.append(1 if (k == "completed" and v) else (0 if k == "completed" else v))
    if not fields:
        with get_conn(db_path) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return row_to_dict(row) if row else None
    params.append(task_id)
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return row_to_dict(row) if row else None


def delete_task(task_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cur.rowcount > 0


def list_events(
    date: Optional[str] = None,
    category: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM events WHERE 1=1"
    params: List[Any] = []
    if date:
        query += " AND date = ?"
        params.append(date)
    if category in ("office", "personal"):
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY date ASC, start_time ASC"
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [row_to_dict(r) for r in rows]


def find_event_conflicts(
    date: str,
    start_time: str,
    end_time: str,
    exclude_id: Optional[int] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM events WHERE date = ? AND start_time < ? AND end_time > ?"
    params: List[Any] = [date, end_time, start_time]
    if exclude_id is not None:
        query += " AND id != ?"
        params.append(exclude_id)
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [row_to_dict(r) for r in rows]


def create_event(data: Dict[str, Any], db_path: Optional[str] = None) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO events (title, category, date, start_time, end_time, location, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["title"],
                data.get("category", "office"),
                data["date"],
                data["start_time"],
                data["end_time"],
                data.get("location", ""),
                data.get("notes", ""),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)


def update_event(event_id: int, updates: Dict[str, Any], db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    allowed = {"title", "category", "date", "start_time", "end_time", "location", "notes"}
    fields = []
    params: List[Any] = []
    for k, v in updates.items():
        if k in allowed and v is not None:
            fields.append(f"{k} = ?")
            params.append(v)
    if not fields:
        with get_conn(db_path) as conn:
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            return row_to_dict(row) if row else None
    params.append(event_id)
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE events SET {', '.join(fields)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return row_to_dict(row) if row else None


def delete_event(event_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        return cur.rowcount > 0


def list_reminders(
    include_dismissed: bool = False,
    category: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM reminders WHERE 1=1"
    params: List[Any] = []
    if not include_dismissed:
        query += " AND dismissed = 0"
    if category in ("office", "personal"):
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY dismissed ASC, remind_at ASC"
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [row_to_dict(r) for r in rows]


def create_reminder(data: Dict[str, Any], db_path: Optional[str] = None) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO reminders (title, category, remind_at, notes, dismissed, created_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (
                data["title"],
                data.get("category", "personal"),
                data["remind_at"],
                data.get("notes", ""),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)


def update_reminder(reminder_id: int, updates: Dict[str, Any], db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    allowed = {"title", "category", "remind_at", "notes", "dismissed"}
    fields = []
    params: List[Any] = []
    for k, v in updates.items():
        if k in allowed and v is not None:
            fields.append(f"{k} = ?")
            params.append(1 if (k == "dismissed" and v) else (0 if k == "dismissed" else v))
    if not fields:
        with get_conn(db_path) as conn:
            row = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
            return row_to_dict(row) if row else None
    params.append(reminder_id)
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE reminders SET {', '.join(fields)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        return row_to_dict(row) if row else None


def delete_reminder(reminder_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        return cur.rowcount > 0


def add_chat_message(role: str, content: str, actions_json: str = "[]", db_path: Optional[str] = None) -> None:
    now = datetime.utcnow().isoformat()
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_history (role, content, actions_json, created_at) VALUES (?, ?, ?, ?)",
            (role, content, actions_json, now),
        )


def get_chat_history(limit: int = 40, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM chat_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in reversed(rows)]


def clear_chat_history(db_path: Optional[str] = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM chat_history")
