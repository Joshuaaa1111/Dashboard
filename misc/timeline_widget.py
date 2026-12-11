import hashlib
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
    # Convert HSV (hue, 0.65 saturation, 0.85 value) to RGB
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
        self.intervals: list[dict] = []
        self._rendered_rects: list[tuple[float, float, dict]] = []

        self.set_content_height(64)
        self.set_hexpand(True)
        self.set_has_tooltip(True)
        self.set_draw_func(self._on_draw)
        self.connect("query-tooltip", self._on_query_tooltip)

    def set_data(self, day_str: str, intervals: list[dict]):
        """Updates the widget with a 'YYYY-MM-DD' date string and get_day_timeline() output."""
        dt = datetime.strptime(day_str, "%Y-%m-%d")
        self.day_start_ts = dt.timestamp()
        self.intervals = intervals
        self.queue_draw()

    def _on_draw(self, area, cr, width, height):
        self._rendered_rects.clear()
        seconds_in_day = 86400.0
        bar_y = 6
        bar_h = height - 26

        # Background track
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.15)
        cr.rectangle(0, bar_y, width, bar_h)
        cr.fill()

        # Draw each active app segment
        for seg in self.intervals:
            x1 = max(0.0, (seg["start_ts"] - self.day_start_ts) / seconds_in_day) * width
            x2 = min(1.0, (seg["end_ts"] - self.day_start_ts) / seconds_in_day) * width
            w = max(1.5, x2 - x1)

            r, g, b = _color_for_app(seg["name"], seg.get("color_hex"))
            cr.set_source_rgb(r, g, b)
            cr.rectangle(x1, bar_y, w, bar_h)
            cr.fill()

            self._rendered_rects.append((x1, x1 + w, seg))

        # Draw 3-hour axis ticks & labels along the bottom
        cr.set_source_rgba(0.6, 0.6, 0.6, 0.8)
        cr.set_font_size(10)
        for hour in range(0, 25, 3):
            x = (hour / 24.0) * width
            cr.move_to(x, bar_y + bar_h + 2)
            cr.line_to(x, bar_y + bar_h + 6)
            cr.stroke()

            if hour < 24:
                label = f"{hour:02d}:00"
                cr.move_to(min(x + 2, width - 30), height - 3)
                cr.show_text(label)

    def _on_query_tooltip(self, widget, x, y, keyboard_mode, tooltip):
        for x1, x2, seg in reversed(self._rendered_rects):
            if x1 <= x <= x2:
                start_str = datetime.fromtimestamp(seg["start_ts"]).strftime("%H:%M:%S")
                end_str = datetime.fromtimestamp(seg["end_ts"]).strftime("%H:%M:%S")
                mins = int((seg["end_ts"] - seg["start_ts"]) // 60)
                secs = int((seg["end_ts"] - seg["start_ts"]) % 60)
                tooltip.set_text(f"{seg['name']} ({mins}m {secs}s)\n{start_str} – {end_str}")
                return True
        return False
