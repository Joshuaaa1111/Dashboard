import json
import sqlite3
import subprocess
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

DB_PATH = Path.home() / ".local" / "share" / "dashboard" / "dashboard.db"
DB_RO_URI = f"file:{DB_PATH}?mode=ro"

def _merged_duration(segments: list[tuple[float, float]]) -> float:
    """Merges overlapping [start, end] intervals so multiple windows of one app aren't double-counted."""
    if not segments:
        return 0.0
    sorted_segs = sorted(segments, key=lambda s: s[0])
    merged_start, merged_end = sorted_segs[0]
    total = 0.0

    for start, end in sorted_segs[1:]:
        if start <= merged_end:
            merged_end = max(merged_end, end)
        else:
            total += merged_end - merged_start
            merged_start, merged_end = start, end

    total += merged_end - merged_start
    return total

def get_day_timeline(day_str: str, include_live: bool = True) -> list[dict]:
    """Fetches chronological active timeline segments for a given day ('YYYY-MM-DD')."""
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

def get_day_summary(day_str: str, include_live: bool = True) -> list[dict]:
    """Fetches active seconds and merged total open seconds per app for a day."""
    if not DB_PATH.exists():
        return []

    is_today = include_live and (day_str == date.today().isoformat())
    day_start_ts = datetime.strptime(day_str, "%Y-%m-%d").timestamp()
    now = time.time()

    with sqlite3.connect(DB_RO_URI, uri=True) as conn:
        conn.row_factory = sqlite3.Row

        # 1. Fetch active focused totals
        active_rows = conn.execute(
            """
            SELECT
                a.id AS app_id,
                a.wm_class,
                COALESCE(a.display_name, a.wm_class) AS name,
                a.category,
                a.color_hex,
                SUM(i.end_ts - i.start_ts) AS active_seconds
            FROM intervals i
            JOIN apps a ON i.app_id = a.id
            WHERE i.day = ?
            GROUP BY a.id
            """,
            (day_str,),
        ).fetchall()

        # 2. Fetch raw open window intervals
        open_rows = conn.execute(
            """
            SELECT
                a.id AS app_id,
                a.wm_class,
                COALESCE(a.display_name, a.wm_class) AS name,
                a.category,
                a.color_hex,
                o.start_ts,
                o.end_ts
            FROM open_intervals o
            JOIN apps a ON o.app_id = a.id
            WHERE o.day = ?
            """,
            (day_str,),
        ).fetchall()

        all_apps = {
            r["wm_class"]: dict(r)
            for r in conn.execute(
                "SELECT id AS app_id, wm_class, COALESCE(display_name, wm_class) AS name, category, color_hex FROM apps"
            ).fetchall()
        }

    apps_data: dict[str, dict] = {}
    open_segments: dict[str, list[tuple[float, float]]] = defaultdict(list)

    for r in active_rows:
        wm = r["wm_class"]
        apps_data[wm] = {
            "app_id": r["app_id"],
            "wm_class": wm,
            "name": r["name"],
            "category": r["category"],
            "color_hex": r["color_hex"],
            "total_seconds": float(r["active_seconds"] or 0.0),
            "open_seconds": 0.0,
        }

    for r in open_rows:
        wm = r["wm_class"]
        if wm not in apps_data:
            apps_data[wm] = {
                "app_id": r["app_id"],
                "wm_class": wm,
                "name": r["name"],
                "category": r["category"],
                "color_hex": r["color_hex"],
                "total_seconds": 0.0,
                "open_seconds": 0.0,
            }
        open_segments[wm].append((r["start_ts"], r["end_ts"]))

    # Include unflushed live segments up to the 60s checkpoint if viewing today
    if is_today:
        live_active = _get_live_segment(None)
        if live_active:
            wm = live_active["wm_class"]
            last_end = _get_last_flushed_end("intervals", day_str, wm)
            if last_end and last_end < now:
                if wm not in apps_data:
                    apps_data[wm] = {
                        "app_id": live_active["app_id"],
                        "wm_class": wm,
                        "name": live_active["name"],
                        "category": live_active["category"],
                        "color_hex": live_active["color_hex"],
                        "total_seconds": 0.0,
                        "open_seconds": 0.0,
                    }
                apps_data[wm]["total_seconds"] += min(60.0, now - max(last_end, day_start_ts))

        for wm in _get_live_open_classes():
            last_end = _get_last_flushed_end("open_intervals", day_str, wm)
            seg_start = max(day_start_ts, now - 60.0)
            if last_end:
                seg_start = max(seg_start, max(day_start_ts, last_end))
            if seg_start < now:
                if wm not in apps_data:
                    meta = all_apps.get(wm, {})
                    apps_data[wm] = {
                        "app_id": meta.get("app_id"),
                        "wm_class": wm,
                        "name": meta.get("name", wm),
                        "category": meta.get("category", "Uncategorized"),
                        "color_hex": meta.get("color_hex"),
                        "total_seconds": 0.0,
                        "open_seconds": 0.0,
                    }
                open_segments[wm].append((seg_start, now))

    # Merge overlapping open windows per app and ensure open >= active
    for wm, info in apps_data.items():
        merged_open = _merged_duration(open_segments[wm])
        info["open_seconds"] = max(info["total_seconds"], merged_open)

    return sorted(
        apps_data.values(),
        key=lambda item: (item["total_seconds"], item["open_seconds"]),
        reverse=True,
    )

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

def _get_last_flushed_end(table: str, day_str: str, wm_class: str) -> float | None:
    with sqlite3.connect(DB_RO_URI, uri=True) as conn:
        row = conn.execute(
            f"""
            SELECT MAX(t.end_ts)
            FROM {table} t
            JOIN apps a ON t.app_id = a.id
            WHERE t.day = ? AND a.wm_class = ?
            """,
            (day_str, wm_class),
        ).fetchone()
    return row[0] if row and row[0] else None

def _get_live_open_classes() -> set[str]:
    try:
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True)
        return {c["class"] for c in json.loads(out) if c.get("class")}
    except Exception:
        return set()

def _get_live_segment(last_end_ts: float | None) -> dict | None:
    try:
        out = subprocess.check_output(["hyprctl", "activewindow", "-j"], text=True)
        win = json.loads(out)
        wm_class = win.get("class")
        if not wm_class:
            return None

        now = time.time()
        start_ts = max(now - 60.0, last_end_ts) if last_end_ts and last_end_ts <= now else now - 60.0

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
