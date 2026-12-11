import json
import sqlite3
import subprocess
import time
from datetime import date
from pathlib import Path

DB_PATH = Path.home() / ".local" / "share" / "dashboard" / "dashboard.db"
DB_RO_URI = f"file:{DB_PATH}?mode=ro"


def get_day_timeline(day_str: str, include_live: bool = True) -> list[dict]:
    """Fetches chronological timeline segments for a given day ('YYYY-MM-DD')."""
    if not DB_PATH.exists():
        return []

    with sqlite3.connect(DB_RO_URI, uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT 
                a.id AS app_id,
                a.wm_class,
                COALESCE(a.display_name, a.wm_class) AS name,
                a.category,
                a.color_hex,
                i.start_ts,
                i.end_ts
            FROM intervals i
            JOIN apps a ON i.app_id = a.id
            WHERE i.day = ?
            ORDER BY i.start_ts ASC
            """,
            (day_str,),
        ).fetchall()

    timeline = [dict(r) for r in rows]

    if include_live and day_str == date.today().isoformat():
        live_block = _get_live_segment(timeline[-1]["end_ts"] if timeline else None)
        if live_block:
            timeline.append(live_block)

    return timeline


def get_day_summary(day_str: str) -> list[dict]:
    """Fetches total active seconds per app for a day, sorted most-used first."""
    if not DB_PATH.exists():
        return []

    with sqlite3.connect(DB_RO_URI, uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT 
                a.id AS app_id,
                a.wm_class,
                COALESCE(a.display_name, a.wm_class) AS name,
                a.category,
                a.color_hex,
                SUM(i.end_ts - i.start_ts) AS total_seconds
            FROM intervals i
            JOIN apps a ON i.app_id = a.id
            WHERE i.day = ?
            GROUP BY a.id
            ORDER BY total_seconds DESC
            """,
            (day_str,),
        ).fetchall()

    return [dict(r) for r in rows]


def update_app_metadata(
    app_id: int,
    display_name: str | None = None,
    category: str | None = None,
    color_hex: str | None = None,
):
    """Updates friendly name, category, or timeline hex color for an app."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute(
            """
            UPDATE apps
            SET display_name = COALESCE(?, display_name),
                category = COALESCE(?, category),
                color_hex = COALESCE(?, color_hex)
            WHERE id = ?
            """,
            (display_name, category, color_hex, app_id),
        )
        conn.commit()


def _get_live_segment(last_end_ts: float | None) -> dict | None:
    """Appends the currently focused Hyprland window so today's timeline updates live."""
    try:
        out = subprocess.check_output(["hyprctl", "activewindow", "-j"], text=True)
        win = json.loads(out)
        wm_class = win.get("class")
        if not wm_class:
            return None

        now = time.time()
        start_ts = last_end_ts if (last_end_ts and last_end_ts <= now) else now - 1

        with sqlite3.connect(DB_RO_URI, uri=True) as conn:
            conn.row_factory = sqlite3.Row
            app = conn.execute("SELECT * FROM apps WHERE wm_class = ?", (wm_class,)).fetchone()

        return {
            "app_id": app["id"] if app else None,
            "wm_class": wm_class,
            "name": (app["display_name"] or wm_class) if app else wm_class,
            "category": app["category"] if app else "Uncategorized",
            "color_hex": app["color_hex"] if app else None,
            "start_ts": start_ts,
            "end_ts": now,
        }
    except Exception:
        return None
