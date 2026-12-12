from datetime import date, timedelta
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib

from misc.usage_repo import get_day_timeline, get_day_summary
from misc.timeline_widget import DayTimeline

def _format_duration(seconds: float) -> str:
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"

class UsagePage(Adw.Bin):
    def __init__(self):
        super().__init__()
        self.selected_date = date.today()
        self._timer_id: int | None = None

        self._build_ui()
        self.refresh()

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    def _build_ui(self):
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(900)
        clamp.set_margin_top(24)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)

        root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)

        # --- Header & Date Navigation ---
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        title_label = Gtk.Label(label="Screen Usage")
        title_label.add_css_class("title-1")
        title_label.set_halign(Gtk.Align.START)
        title_label.set_hexpand(True)

        nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        nav_box.add_css_class("linked")

        prev_btn = Gtk.Button(icon_name="go-previous-symbolic")
        prev_btn.set_tooltip_text("Previous Day")
        prev_btn.connect("clicked", lambda _: self._shift_day(-1))

        self.date_btn = Gtk.Button(label="Today")
        self.date_btn.set_tooltip_text("Jump to Today")
        self.date_btn.connect("clicked", lambda _: self._jump_today())

        self.next_btn = Gtk.Button(icon_name="go-next-symbolic")
        self.next_btn.set_tooltip_text("Next Day")
        self.next_btn.connect("clicked", lambda _: self._shift_day(1))

        nav_box.append(prev_btn)
        nav_box.append(self.date_btn)
        nav_box.append(self.next_btn)

        header_box.append(title_label)
        header_box.append(nav_box)
        root_box.append(header_box)

        # --- Hourly Activity Chart Card ---
        timeline_group = Adw.PreferencesGroup()
        timeline_group.set_title("Hourly Active Usage")

        timeline_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        timeline_card.add_css_class("card")
        timeline_card.set_margin_top(6)
        for side in ("top", "bottom", "start", "end"):
            getattr(timeline_card, f"set_margin_{side}")(6)

        self.timeline = DayTimeline()
        self.timeline.set_margin_top(8)
        self.timeline.set_margin_bottom(8)
        self.timeline.set_margin_start(12)
        self.timeline.set_margin_end(12)
        timeline_card.append(self.timeline)

        timeline_group.add(timeline_card)
        root_box.append(timeline_group)

        # --- App Breakdown List ---
        self.apps_group = Adw.PreferencesGroup()
        self.apps_group.set_title("Application Breakdown")
        self.apps_group.set_description("Total active time: 0s")

        self.apps_list = Gtk.ListBox()
        self.apps_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.apps_list.add_css_class("boxed-list")
        self.apps_group.add(self.apps_list)

        root_box.append(self.apps_group)

        clamp.set_child(root_box)
        scrolled.set_child(clamp)
        self.set_child(scrolled)

    def _shift_day(self, delta_days: int):
        target = self.selected_date + timedelta(days=delta_days)
        if target <= date.today():
            self.selected_date = target
            self.refresh()

    def _jump_today(self):
        self.selected_date = date.today()
        self.refresh()

    def refresh(self) -> bool:
        day_str = self.selected_date.isoformat()
        is_today = self.selected_date == date.today()

        self.date_btn.set_label("Today" if is_today else day_str)
        self.next_btn.set_sensitive(not is_today)

        # 1. Update Hourly Active Chart
        intervals = get_day_timeline(day_str, include_live=is_today)
        self.timeline.set_data(day_str, intervals)

        # 2. Update App Summary List (Active vs. Total Open)
        summary = get_day_summary(day_str, include_live=is_today)
        total_active = sum(item["total_seconds"] for item in summary)
        self.apps_group.set_description(f"Total active time: {_format_duration(total_active)}")

        while (child := self.apps_list.get_first_child()) is not None:
            self.apps_list.remove(child)

        if not summary:
            empty_row = Adw.ActionRow()
            empty_row.set_title("No activity recorded for this day")
            self.apps_list.append(empty_row)
            return True

        for item in summary:
            active_sec = item["total_seconds"]
            open_sec = item["open_seconds"]
            idle_sec = max(0.0, open_sec - active_sec)

            row = Adw.ActionRow()
            row.set_title(GLib.markup_escape_text(item["name"]))

            # Subtitle shows Open duration and Idle/Background time
            subtitle_parts = [f"Open: {_format_duration(open_sec)}"]
            if idle_sec >= 60:
                subtitle_parts.append(f"Background/Idle: {_format_duration(idle_sec)}")
            if item["name"] != item["wm_class"]:
                subtitle_parts.append(item["wm_class"])
            row.set_subtitle(GLib.markup_escape_text("  •  ".join(subtitle_parts)))

            # Right-side badge shows Active focus time & percentage
            pct = (active_sec / total_active * 100) if total_active > 0 else 0
            badge = Gtk.Label(label=f"Active: {_format_duration(active_sec)} ({pct:.0f}%)")
            badge.add_css_class("dim-label")
            badge.set_valign(Gtk.Align.CENTER)
            row.add_suffix(badge)

            self.apps_list.append(row)

        return True

    def _on_map(self, widget):
        widget.refresh()
        if self._timer_id is None:
            self._timer_id = GLib.timeout_add_seconds(15, self.refresh)

    def _on_unmap(self, widget):
        del widget
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
