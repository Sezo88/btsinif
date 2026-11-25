"""SQLite erişim katmanı (WAL modu, thread-safe)."""
import json
import sqlite3
import threading

from .config import DB_PATH, DEFAULT_PREIODS, DEFAULT_SETTINGS

SCHEMA = """
CREATE TABLE IF NOT EXISTS students(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_no TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    class_name TEXT NOT NULL,
    birth_date TEXT,
    role TEXT NOT NULL DEFAULT 'student',
    title TEXT,
    consent INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS photos(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    face_path TEXT,
    source TEXT NOT NULL DEFAULT 'file',
    quality REAL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS embeddings(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    photo_id INTEGER REFERENCES photos(id) ON DELETE CASCADE,
    vector BLOB NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS arrivals(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    ts REAL NOT NULL,
    day TEXT NOT NULL,
    similarity REAL,
    snapshot TEXT
);
CREATE INDEX IF NOT EXISTS ix_arrivals_day ON arrivals(day);
CREATE INDEX IF NOT EXISTS ix_arrivals_student ON arrivals(student_id, ts);
CREATE TABLE IF NOT EXISTS unknowns(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    snapshot TEXT,
    vector BLOB,
    best_student_id INTEGER,
    best_sim REAL
);
CREATE TABLE IF NOT EXISTS settings(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS periods(
    period INTEGER PRIMARY KEY,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timetable(
    day_of_week INTEGER NOT NULL,
    period INTEGER NOT NULL,
    class_name TEXT NOT NULL,
    subject TEXT DEFAULT 'Bilişim Teknolojileri',
    PRIMARY KEY (day_of_week, period)
);
"""


class DB:
    def __init__(self, path=DB_PATH):
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)
            cols = {r[1] for r in self.conn.execute("PRAGMA table_info(students)").fetchall()}
            if "role" not in cols:
                self.conn.execute("ALTER TABLE students ADD COLUMN role TEXT NOT NULL DEFAULT 'student'")
            if "title" not in cols:
                self.conn.execute("ALTER TABLE students ADD COLUMN title TEXT")
            if self.conn.execute("SELECT COUNT(*) FROM periods").fetchone()[0] == 0:
                for p in DEFAULT_PREIODS:
                    self.conn.execute(
                        "INSERT INTO periods(period, start_time, end_time) VALUES(?,?,?)",
                        (p["period"], p["start"], p["end"]),
                    )
        self._settings_cache = None

    def q(self, sql, params=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql, params=()):
        with self.lock:
            r = self.conn.execute(sql, params).fetchone()
            return dict(r) if r else None

    def ex(self, sql, params=()):
        with self.lock:
            cur = self.conn.execute(sql, params)
            return cur.lastrowid

    # ---- ayarlar ----
    def get_settings(self):
        if self._settings_cache is None:
            s = dict(DEFAULT_SETTINGS)
            for r in self.q("SELECT key, value FROM settings"):
                try:
                    s[r["key"]] = json.loads(r["value"])
                except Exception:
                    pass
            self._settings_cache = s
        return dict(self._settings_cache)

    def set_settings(self, values: dict):
        with self.lock:
            for k, v in values.items():
                if k not in DEFAULT_SETTINGS:
                    continue
                default = DEFAULT_SETTINGS[k]
                try:
                    if isinstance(default, bool):
                        v = bool(v)
                    elif isinstance(default, int):
                        v = int(v)
                    elif isinstance(default, float):
                        v = float(v)
                except (TypeError, ValueError):
                    continue
                self.conn.execute(
                    "INSERT INTO settings(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (k, json.dumps(v, ensure_ascii=False)),
                )
            self._settings_cache = None
        return self.get_settings()
