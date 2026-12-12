import hashlib
from collections import defaultdict
from datetime import datetime
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk


def _color_for_app(name: str, color_hex: str | None) -> tuple[float, float, float]:
    """Parses user-defined hex color or generates a consistent pleasant RGB color."""
    if color_hex:
        rgba = Gdk.RGBA()
        if rgba.parse(color_hex):
            return (rgba.red, rgba.green, rgba.blue)

    digest = hashlib.md5(name.encode("utf-8")).hexdigest()
    hue = int(digest[:4], 16) / 65535.0
    i = int(hue * 6.0)
    f = (hue * 6.0) - i
    v, s = 0.85, 0.65
    p, q, t = v * (1.0 - s), v * (1.0 - s * f), v * (1.0 - s * (1.0 - f))
    i %= 6
    if i == 0:
        return (v, t, p)
    if i == 1:
        return (q, v, p)
    if i == 2:
        return (p, v, t)
    if i == 3:
        return (p, q, v)
    if i == 4:
        return (t, p, v)
    return (v, p, q)


class DayTimeline(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.day_start_ts: float = 0.0
        # 24 buckets: hour (0..23) -> list of (app_name, color_hex, duration_seconds)
        self.hourly_buckets: list[list[tuple[str, str | None, float]]] = [[] for _ in range(24)]
        # Stores (x1, x2, hour_idx) for hover tooltips
        self._rendered_cols: list[tuple[float, float, int]] = []

        self.set_content_height(160)
        self.set_hexpand(True)
        self.set_has_tooltip(True)
        self.set_draw_func(self._on_draw)
        self.connect("query-tooltip", self._on_query_tooltip)

    def set_data(self, day_str: str, intervals: list[dict]):
        """Buckets raw intervals into 24 hourly usage bars (0..60 mins each)."""
        dt = datetime.strptime(day_str, "%Y-%m-%d")
        self.day_start_ts = dt.timestamp()

        # Accumulate seconds per app inside each hour (0..23)
        per_hour_apps: list[dict[str, float]] = [defaultdict(float) for _ in range(24)]
        app_colors: dict[str, str | None] = {}

        for seg in intervals:
            name = seg["name"]
            app_colors[name] = seg.get("color_hex")
            start = max(self.day_start_ts, seg["start_ts"])
            end = min(self.day_start_ts + 86400.0, seg["end_ts"])
            if end <= start:
                continue

            # Walk across hour boundaries if a session spans multiple hours
            cursor = start
            while cursor < end:
                hour_idx = int((cursor - self.day_start_ts) // 3600)
                if not (0 <= hour_idx < 24):
                    break
                next_hour_ts = self.day_start_ts + (hour_idx + 1) * 3600.0
                chunk_end = min(end, next_hour_ts)
                per_hour_apps[hour_idx][name] += (chunk_end - cursor)
                cursor = chunk_end

        # Sort apps inside each hour (largest duration at the bottom of the stack)
        self.hourly_buckets = []
        for hour_idx in range(24):
            sorted_apps = sorted(
                per_hour_apps[hour_idx].items(),
                key=lambda item: item[1],
                reverse=True,
            )
            self.hourly_buckets.append(
                [(name, app_colors.get(name), secs) for name, secs in sorted_apps]
            )

        self.queue_draw()

    def _on_draw(self, area, cr, width, height):
        del area
        self._rendered_cols.clear()

        left_pad = 32.0
        right_pad = 8.0
        top_pad = 10.0
        bottom_pad = 22.0

        chart_w = max(1.0, width - left_pad - right_pad)
        chart_h = max(1.0, height - top_pad - bottom_pad)
        base_y = top_pad + chart_h

        # 1. Horizontal reference lines (0m, 30m, 60m)
        cr.set_font_size(9.5)
        for mins in (0, 30, 60):
            y = base_y - (mins / 60.0) * chart_h
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.18 if mins > 0 else 0.35)
            cr.set_line_width(1.0)
            cr.move_to(left_pad, y)
            cr.line_to(width - right_pad, y)
            cr.stroke()

            if mins > 0:
                cr.set_source_rgba(0.6, 0.6, 0.6, 0.85)
                cr.move_to(2, y + 3)
                cr.show_text(f"{mins}m")

        # 2. Draw 24 hourly stacked bars
        col_step = chart_w / 24.0
        bar_gap = max(2.0, col_step * 0.22)
        bar_w = max(2.0, col_step - bar_gap)

        for hour in range(24):
            x = left_pad + hour * col_step + (bar_gap / 2.0)
            self._rendered_cols.append((left_pad + hour * col_step, left_pad + (hour + 1) * col_step, hour))

            # Subtle full-height background slot
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.07)
            cr.rectangle(x, top_pad, bar_w, chart_h)
            cr.fill()

            # Stack each app's usage upward from the baseline (max 3600s = 100% height)
            current_y = base_y
            for app_name, color_hex, secs in self.hourly_buckets[hour]:
                seg_h = min(chart_h, (secs / 3600.0) * chart_h)
                if seg_h < 0.5:
                    continue
                current_y -= seg_h
                r, g, b = _color_for_app(app_name, color_hex)
                cr.set_source_rgb(r, g, b)
                cr.rectangle(x, current_y, bar_w, seg_h)
                cr.fill()

        # 3. X-axis hour labels every 3 hours
        cr.set_source_rgba(0.6, 0.6, 0.6, 0.85)
        cr.set_font_size(10)
        for hour in range(0, 24, 3):
            x = left_pad + hour * col_step
            cr.move_to(x, height - 5)
            cr.show_text(f"{hour:02d}:00")

    def _on_query_tooltip(self, widget, x, y, keyboard_mode, tooltip):
        del widget, y, keyboard_mode
        for x1, x2, hour in self._rendered_cols:
            if x1 <= x <= x2:
                entries = self.hourly_buckets[hour]
                if not entries:
                    tooltip.set_text(f"{hour:02d}:00 – {(hour + 1) % 24:02d}:00\nNo activity")
                    return True

                total_secs = sum(e[2] for e in entries)
                total_mins = int(round(total_secs / 60.0))
                lines = [f"{hour:02d}:00 – {(hour + 1) % 24:02d}:00 ({total_mins}m total)"]
                for app_name, _, secs in entries[:4]:
                    mins = int(secs // 60)
                    rem_s = int(secs % 60)
                    dur = f"{mins}m {rem_s}s" if mins > 0 else f"{rem_s}s"
                    lines.append(f"• {app_name}: {dur}")
                if len(entries) > 4:
                    lines.append(f"• +{len(entries) - 4} more")

                tooltip.set_text("\n".join(lines))
                return True
        return False
