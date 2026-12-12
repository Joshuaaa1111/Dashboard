import sqlite3
from pathlib import Path

# app-tracker.py in ~/.local/bin/app-tracker.py

DB_DIR = Path.home() / ".local" / "share" / "dashboard"
DB_PATH = DB_DIR / "dashboard.db"

def get_connection(readonly: bool = False):
    """Ensures the directory exists, then connects to the database."""
    DB_DIR.mkdir(parents=True, exist_ok=True)

    if readonly:
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
    
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database and creates tables."""
    with get_connection() as conn:
        cursor = conn.cursor()

        # Apps Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS apps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                wm_class TEXT NOT NULL UNIQUE,
                display_name TEXT,
                category TEXT DEFAULT 'Uncategorized',
                color_hex TEXT
            )
        """)

        # Usage Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS intervals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app_id INTEGER NOT NULL,
                day TEXT NOT NULL,
                start_ts REAL NOT NULL,
                end_ts REAL NOT NULL,
                FOREIGN KEY (app_id) REFERENCES apps(id) ON DELETE CASCADE
            )
        """)

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS open_intervals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app_id INTEGER NOT NULL,
                day TEXT NOT NULL,
                start_ts REAL NOT NULL,
                end_ts REAL NOT NULL,
                FOREIGN KEY (app_id) REFERENCES apps(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_open_intervals_day_start
            ON open_intervals(day, start_ts)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_intervals_day_start
            ON intervals(day, start_ts)
        """)

        # Diary Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS diary_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_date TEXT NOT NULL,
                content TEXT NOT NULL,
                mood TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Tasks Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_name TEXT NOT NULL,
                due_date TEXT,
                priority TEXT,
                is_completed INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
