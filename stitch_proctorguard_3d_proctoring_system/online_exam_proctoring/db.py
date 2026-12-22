"""SQLite database helpers, schema initialization, and safe migrations.

Using Python's built-in sqlite3 module keeps memory usage low and makes
every SQL query easy to read for a college project.
"""

import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('student', 'admin')),
    webcam_consent  INTEGER NOT NULL DEFAULT 0 CHECK (webcam_consent IN (0, 1)),
    consent_at      TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS face_embeddings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL UNIQUE,
    embedding   BLOB NOT NULL,
    model_name  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exams (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT NOT NULL,
    description      TEXT NOT NULL DEFAULT '',
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_by       INTEGER NOT NULL,
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS questions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id        INTEGER NOT NULL,
    question_text  TEXT NOT NULL,
    option_a       TEXT NOT NULL,
    option_b       TEXT NOT NULL,
    option_c       TEXT NOT NULL,
    option_d       TEXT NOT NULL,
    correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
    marks          INTEGER NOT NULL DEFAULT 1 CHECK (marks > 0),
    FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS attempts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id      INTEGER NOT NULL,
    student_id   INTEGER NOT NULL,
    started_at   TEXT NOT NULL,
    ends_at      TEXT NOT NULL,
    submitted_at TEXT,
    status       TEXT NOT NULL DEFAULT 'in_progress'
                 CHECK (status IN ('in_progress', 'submitted', 'auto_submitted', 'terminated')),
    score        INTEGER,
    total_marks  INTEGER,
    verified_at  TEXT,
    FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS answers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id      INTEGER NOT NULL,
    question_id     INTEGER NOT NULL,
    selected_option TEXT CHECK (selected_option IN ('A', 'B', 'C', 'D') OR selected_option IS NULL),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (attempt_id, question_id),
    FOREIGN KEY (attempt_id) REFERENCES attempts (id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES questions (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS proctor_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id  INTEGER NOT NULL,
    event_type  TEXT NOT NULL
                CHECK (event_type IN (
                    'face_absent',
                    'multiple_faces',
                    'face_mismatch',
                    'looking_sideways',
                    'mobile_phone',
                    'tab_switch',
                    'camera_off'
                )),
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    details     TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (attempt_id) REFERENCES attempts (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_questions_exam ON questions (exam_id);
CREATE INDEX IF NOT EXISTS idx_attempts_student ON attempts (student_id);
CREATE INDEX IF NOT EXISTS idx_attempts_exam ON attempts (exam_id);
CREATE INDEX IF NOT EXISTS idx_answers_attempt ON answers (attempt_id);
CREATE INDEX IF NOT EXISTS idx_proctor_events_attempt ON proctor_events (attempt_id);
"""


def _table_sql(conn: sqlite3.Connection, table_name: str) -> str:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row[0] if row and row[0] else ""


def migrate_db(conn: sqlite3.Connection) -> None:
    """Safely widen CHECK constraints on existing SQLite databases without losing data."""
    attempts_sql = _table_sql(conn, "attempts")
    events_sql = _table_sql(conn, "proctor_events")

    needs_attempts = attempts_sql and "'terminated'" not in attempts_sql
    needs_events = events_sql and any(
        token not in events_sql
        for token in ("'looking_sideways'", "'mobile_phone'", "'tab_switch'")
    )
    if not (needs_attempts or needs_events):
        return

    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        if needs_attempts:
            conn.execute(
                """
                CREATE TABLE attempts_new (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    exam_id      INTEGER NOT NULL,
                    student_id   INTEGER NOT NULL,
                    started_at   TEXT NOT NULL,
                    ends_at      TEXT NOT NULL,
                    submitted_at TEXT,
                    status       TEXT NOT NULL DEFAULT 'in_progress'
                                 CHECK (status IN ('in_progress', 'submitted', 'auto_submitted', 'terminated')),
                    score        INTEGER,
                    total_marks  INTEGER,
                    verified_at  TEXT,
                    FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
                    FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                INSERT INTO attempts_new (
                    id, exam_id, student_id, started_at, ends_at, submitted_at,
                    status, score, total_marks, verified_at
                )
                SELECT id, exam_id, student_id, started_at, ends_at, submitted_at,
                       status, score, total_marks, verified_at
                FROM attempts
                """
            )
            conn.execute("DROP TABLE attempts")
            conn.execute("ALTER TABLE attempts_new RENAME TO attempts")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_attempts_student ON attempts (student_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_attempts_exam ON attempts (exam_id)")

        if needs_events:
            conn.execute(
                """
                CREATE TABLE proctor_events_new (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    attempt_id  INTEGER NOT NULL,
                    event_type  TEXT NOT NULL
                                CHECK (event_type IN (
                                    'face_absent',
                                    'multiple_faces',
                                    'face_mismatch',
                                    'looking_sideways',
                                    'mobile_phone',
                                    'tab_switch',
                                    'camera_off'
                                )),
                    started_at  TEXT NOT NULL,
                    ended_at    TEXT,
                    details     TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (attempt_id) REFERENCES attempts (id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                INSERT INTO proctor_events_new (id, attempt_id, event_type, started_at, ended_at, details)
                SELECT id, attempt_id, event_type, started_at, ended_at, details
                FROM proctor_events
                """
            )
            conn.execute("DROP TABLE proctor_events")
            conn.execute("ALTER TABLE proctor_events_new RENAME TO proctor_events")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_proctor_events_attempt ON proctor_events (attempt_id)")

        conn.commit()
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def get_db() -> sqlite3.Connection:
    """Return a per-request SQLite connection with row access by column name."""
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE_PATH"])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(exception=None) -> None:
    """Close the SQLite connection at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(db_path: Path | None = None) -> None:
    """Create all tables and apply safe constraint migrations if needed."""
    if db_path is None:
        db = get_db()
        db.executescript(SCHEMA_SQL)
        migrate_db(db)
        db.commit()
        return

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(SCHEMA_SQL)
        migrate_db(conn)
        conn.commit()
    finally:
        conn.close()


def init_app(app) -> None:
    """Register teardown hook and ensure schema exists on startup."""
    app.teardown_appcontext(close_db)
    init_db(Path(app.config["DATABASE_PATH"]))
