"""SQLite storage. Single file DB, gitignored."""
import json, sqlite3, time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "lostfound.db"
UPLOAD_DIR = BASE_DIR / "uploads"; UPLOAD_DIR.mkdir(exist_ok=True)

def conn():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS items(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          kind TEXT CHECK(kind IN ('lost','found')),
          title TEXT, description TEXT, ai_description TEXT,
          image_path TEXT, lat REAL, lon REAL, ts REAL,
          contact TEXT, embedding TEXT, status TEXT DEFAULT 'open');
        CREATE TABLE IF NOT EXISTS matches(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          lost_id INTEGER, found_id INTEGER, score REAL,
          questions TEXT, answers TEXT, verdict TEXT DEFAULT 'pending');
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          to_contact TEXT, message TEXT, ts REAL);
        """)

def add_item(kind, title, description, ai_description, image_path, lat, lon, contact, embedding, ts=None):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO items(kind,title,description,ai_description,image_path,lat,lon,ts,contact,embedding)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (kind, title, description, ai_description, image_path, lat, lon,
             ts or time.time(), contact, json.dumps(embedding)))
        return cur.lastrowid

def get_item(item_id):
    with conn() as c:
        return c.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()

def open_items(kind):
    with conn() as c:
        return c.execute("SELECT * FROM items WHERE kind=? AND status='open'", (kind,)).fetchall()

def save_match(lost_id, found_id, score, questions):
    with conn() as c:
        cur = c.execute("INSERT INTO matches(lost_id,found_id,score,questions) VALUES(?,?,?,?)",
                        (lost_id, found_id, score, json.dumps(questions)))
        return cur.lastrowid

_MATCH_FIELDS = {"lost_id", "found_id", "score", "questions", "answers", "verdict"}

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
        q = "SELECT * FROM matches" + (" WHERE verdict=?" if status else "")
        return c.execute(q, (status,) if status else ()).fetchall()

def update_match(match_id, **fields):
    invalid = set(fields) - _MATCH_FIELDS
    if invalid:
        raise ValueError(f"Unsupported match fields: {sorted(invalid)}")
    keys = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE matches SET {keys} WHERE id=?", (*fields.values(), match_id))

def close_items(*ids):
    with conn() as c:
        for i in ids:
            c.execute("UPDATE items SET status='recovered' WHERE id=?", (i,))

def add_notification(to_contact, message):
    with conn() as c:
        c.execute("INSERT INTO notifications(to_contact,message,ts) VALUES(?,?,?)",
                  (to_contact, message, time.time()))

def notifications():
    with conn() as c:
        return c.execute("SELECT * FROM notifications ORDER BY ts DESC").fetchall()
