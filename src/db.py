"""SQLite storage with automatic schema migrations. Single file DB, gitignored."""
from contextlib import contextmanager
import json, os, sqlite3, time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path("/tmp/lostandfound") if os.getenv("VERCEL") else BASE_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "lostfound.db"
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

_MATCH_FIELDS = {
    "lost_id",
    "found_id",
    "score",
    "questions",
    "answers",
    "verdict",
    "attempts",
    "last_reason",
    "last_confidence",
    "breakdown",
    "updated_ts",
}


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def _ensure_columns(c, table: str, columns: dict[str, str]):
    existing = {row["name"] for row in c.execute(f"PRAGMA table_info({table})").fetchall()}
    for name, ddl in columns.items():
        if name not in existing:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS items(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          kind TEXT CHECK(kind IN ('lost','found')),
          title TEXT, description TEXT, ai_description TEXT,
          image_path TEXT, lat REAL, lon REAL, ts REAL,
          contact TEXT, embedding TEXT, status TEXT DEFAULT 'open',
          location_name TEXT, event_ts REAL);
        CREATE TABLE IF NOT EXISTS matches(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          lost_id INTEGER, found_id INTEGER, score REAL,
          questions TEXT, answers TEXT, verdict TEXT DEFAULT 'pending',
          attempts INTEGER DEFAULT 0, last_reason TEXT,
          last_confidence REAL, breakdown TEXT, updated_ts REAL);
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          to_contact TEXT, message TEXT, ts REAL,
          channel TEXT DEFAULT 'in-app', status TEXT DEFAULT 'sent');
        """)
        _ensure_columns(c, "items", {"location_name": "TEXT", "event_ts": "REAL"})
        _ensure_columns(
            c,
            "matches",
            {
                "attempts": "INTEGER DEFAULT 0",
                "last_reason": "TEXT",
                "last_confidence": "REAL",
                "breakdown": "TEXT",
                "updated_ts": "REAL",
            },
        )
        _ensure_columns(
            c,
            "notifications",
            {"channel": "TEXT DEFAULT 'in-app'", "status": "TEXT DEFAULT 'sent'"},
        )


def add_item(
    kind,
    title,
    description,
    ai_description,
    image_path,
    lat,
    lon,
    contact,
    embedding,
    ts=None,
    location_name=None,
    event_ts=None,
):
    now = ts or time.time()
    ev_ts = event_ts if event_ts is not None else now
    with conn() as c:
        cur = c.execute(
            "INSERT INTO items(kind,title,description,ai_description,image_path,lat,lon,ts,contact,embedding,location_name,event_ts)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                kind,
                title,
                description,
                ai_description,
                image_path,
                lat,
                lon,
                now,
                contact,
                json.dumps(embedding),
                location_name,
                ev_ts,
            ),
        )
        return cur.lastrowid


def get_item(item_id):
    with conn() as c:
        return c.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()


def get_items(kind=None, status=None):
    clauses, params = [], []
    if kind:
        clauses.append("kind=?")
        params.append(kind)
    if status:
        clauses.append("status=?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with conn() as c:
        return c.execute(f"SELECT * FROM items{where} ORDER BY ts DESC", params).fetchall()


def open_items(kind):
    return get_items(kind=kind, status="open")


def save_match(lost_id, found_id, score, questions, breakdown=None):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO matches(lost_id,found_id,score,questions,breakdown,updated_ts) VALUES(?,?,?,?,?,?)",
            (
                lost_id,
                found_id,
                score,
                json.dumps(questions),
                json.dumps(breakdown) if breakdown is not None else None,
                time.time(),
            ),
        )
        return cur.lastrowid


def get_match(match_id):
    with conn() as c:
        return c.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()


def match_exists(lost_id, found_id):
    with conn() as c:
        row = c.execute(
            "SELECT 1 FROM matches WHERE lost_id=? AND found_id=? LIMIT 1",
            (lost_id, found_id),
        ).fetchone()
        return row is not None


def get_matches(status=None):
    with conn() as c:
        q = "SELECT * FROM matches" + (" WHERE verdict=?" if status else "") + " ORDER BY id DESC"
        return c.execute(q, (status,) if status else ()).fetchall()


def update_match(match_id, **fields):
    invalid = set(fields) - _MATCH_FIELDS
    if invalid:
        raise ValueError(f"Unsupported match fields: {sorted(invalid)}")
    fields["updated_ts"] = time.time()
    keys = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE matches SET {keys} WHERE id=?", (*fields.values(), match_id))


def close_items(*ids):
    with conn() as c:
        for i in ids:
            c.execute("UPDATE items SET status='recovered' WHERE id=?", (i,))


def add_notification(to_contact, message, channel="in-app", status="sent"):
    with conn() as c:
        c.execute(
            "INSERT INTO notifications(to_contact,message,ts,channel,status) VALUES(?,?,?,?,?)",
            (to_contact, message, time.time(), channel, status),
        )


def notifications():
    with conn() as c:
        return c.execute("SELECT * FROM notifications ORDER BY ts DESC").fetchall()


def clear_all():
    """Reset all tables for clean demo resets."""
    with conn() as c:
        c.executescript("""
        DELETE FROM notifications;
        DELETE FROM matches;
        DELETE FROM items;
        DELETE FROM sqlite_sequence WHERE name IN ('items','matches','notifications');
        """)


def stats() -> dict:
    with conn() as c:
        total_items = c.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        open_count = c.execute("SELECT COUNT(*) FROM items WHERE status='open'").fetchone()[0]
        recovered_count = c.execute("SELECT COUNT(*) FROM items WHERE status='recovered'").fetchone()[0]
        total_matches = c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        pending_matches = c.execute("SELECT COUNT(*) FROM matches WHERE verdict='pending'").fetchone()[0]
        verified_matches = c.execute("SELECT COUNT(*) FROM matches WHERE verdict='verified'").fetchone()[0]
    return {
        "total_items": total_items,
        "open_items": open_count,
        "recovered_items": recovered_count,
        "total_matches": total_matches,
        "pending_matches": pending_matches,
        "verified_matches": verified_matches,
        "recovery_rate": (recovered_count / total_items * 100.0) if total_items else 0.0,
    }
