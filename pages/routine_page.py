import calendar
import fcntl
import json
import os
import subprocess
import shutil
import sys
import tempfile

from datetime import date, datetime, time, timedelta
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib


APP_ID = "com.joshua.dashboard"
NOTIFIER_SERVICE = "dashboard-routine-notifier"


# =============================================================================
# EDIT YOUR ROUTINE HERE
# =============================================================================
# One block per weekday (Monday first). Add/remove entries freely:
#   ("HH:MM", "Task name")   -- 24-hour time, e.g. ("22:00", "Sleep")
# A task runs from its time until the next task's time. Times do not need
# to be typed in order (they are sorted for you), but keeping them in
# order makes this list easier to read.
# Times before a day's first entry use the previous day's last entry
# (overnight wrap), so e.g. "Sleep" at 22:00 covers the small hours too.
ROUTINE = {
    "monday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
    "tuesday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
    "wednesday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
    "thursday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
    "friday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
    "saturday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
    "sunday": [
        ("08:00", "Wake up"),
        ("18:00", "Rest"),
        ("22:00", "Sleep"),
    ],
}
# =============================================================================

DEFAULT_SOUND = "/home/joshua/Downloads/vineboom.mp3"

def play_sound(sound_path: str | Path = DEFAULT_SOUND):
    if not sound_path:
        return
    path = Path(sound_path)
    if not path.is_file() or not shutil.which("paplay"):
        return
    try:
        subprocess.run(
            ["paplay", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False
        )
    except OSError as error:
        print(f"Could not play notification sound: {error}", file=sys.stderr)

def notify(title, message, urgency="normal", icon="dialog-information"):
    # Check if notify-send is installed so the script doesn't crash on headless servers
    if shutil.which("notify-send"):
        subprocess.run([
            "notify-send",
            "-u", urgency,
            "-i", icon,
            title,
            message
        ], check=True)
    else:
        # Fallback to terminal print if no desktop notification tool exists
        print(f"[{urgency.upper()}] {title}: {message}")


def _state_path() -> Path:
    state_dir = Path(
        os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")
    )
    return state_dir / APP_ID / "routine-task.json"


def check_task_change(now=None, routine=ROUTINE, state_path=None):
    """Notify once when the active routine task changes."""
    now = now or datetime.now()
    _, current, _ = resolve(now, routine)
    task = current[1] if current is not None else None
    state_path = Path(state_path) if state_path is not None else _state_path()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = state_path.with_suffix(state_path.suffix + ".lock")

    changed_to = None
    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            try:
                previous = json.loads(state_path.read_text(encoding="utf-8"))["task"]
            except FileNotFoundError:
                previous = task
            except (json.JSONDecodeError, KeyError, TypeError) as error:
                print(
                    f"Could not read routine notification state at {state_path}: {error}",
                    file=sys.stderr,
                )
                previous = task

            if previous != task and task is not None:
                changed_to = task

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=state_path.parent,
                delete=False,
            ) as state_file:
                json.dump({"task": task}, state_file)
                temporary_path = Path(state_file.name)
            os.replace(temporary_path, state_path)
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)

    if changed_to is not None:
        notify("Routine task changed", f"It's time for: {changed_to}")
        play_sound()


def _systemd_quote(value: str) -> str:
    escaped = value.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def install_background_notifier():
    """Install a user timer that checks the routine while the app is closed."""
    config_dir = Path(
        os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
    ) / "systemd" / "user"
    config_dir.mkdir(parents=True, exist_ok=True)

    service_path = Path(__file__).resolve()
    service_contents = (
        "[Unit]\n"
        "Description=Check Dashboard routine task changes\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart={_systemd_quote(sys.executable)} "
        f"{_systemd_quote(str(service_path))} --notify-check\n"
    )
    timer_contents = (
        "[Unit]\n"
        "Description=Check Dashboard routine every minute\n\n"
        "[Timer]\n"
        "OnBootSec=15s\n"
        "OnUnitActiveSec=1min\n"
        f"Unit={NOTIFIER_SERVICE}.service\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )

    units = {
        config_dir / f"{NOTIFIER_SERVICE}.service": service_contents,
        config_dir / f"{NOTIFIER_SERVICE}.timer": timer_contents,
    }
    changed = False
    for path, contents in units.items():
        if not path.exists() or path.read_text(encoding="utf-8") != contents:
            path.write_text(contents, encoding="utf-8")
            changed = True

    if changed:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(
        ["systemctl", "--user", "enable", "--now", f"{NOTIFIER_SERVICE}.timer"],
        check=True,
    )


# weekday() is Monday=0 .. Sunday=6, so keep this order.
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _entries_for(day: date, routine=ROUTINE):
    """(start_datetime, task) pairs for `day`, sorted by time."""
    name = _WEEKDAYS[day.weekday()]
    entries = []
    for value, task in routine.get(name, []):
        try:
            start = time.fromisoformat(value)
        except ValueError:
            raise ValueError(
                f'Invalid time {value!r} in ROUTINE[{name!r}] — use "HH:MM", e.g. "22:00"'
            ) from None
        entries.append((datetime.combine(day, start), task))
    entries.sort(key=lambda entry: entry[0])
    return entries


def resolve(now: datetime, routine=ROUTINE):
    """Return (today_entries, current, next), each (datetime, task) or None.

    `current` wraps to the previous day's last entry before today's first
    entry; `next` wraps to tomorrow's first entry after today's last one.
    """
    today = _entries_for(now.date(), routine)

    current = None
    nxt = None
    for entry in today:
        if entry[0] <= now:
            current = entry
        else:
            nxt = entry
            break

    if current is None:
        yesterday = _entries_for(now.date() - timedelta(days=1), routine)
        if yesterday:
            current = yesterday[-1]

    if nxt is None:
        tomorrow = _entries_for(now.date() + timedelta(days=1), routine)
        if tomorrow:
            nxt = tomorrow[0]

    return today, current, nxt


def _format_time(moment: datetime) -> str:
    return moment.strftime("%H:%M")


def _format_duration(delta: timedelta) -> str:
    total = int(delta.total_seconds())
    hours, rem = divmod(total, 3600)
    minutes = rem // 60
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m"
    return "<1m"


class RoutinePage(Adw.Bin):

    def __init__(self, routine=None, **kwargs):
        super().__init__(**kwargs)
        self.routine = routine if routine is not None else ROUTINE
        self._timer_id = None
        self._list_key = None

        self._build_ui()
        if self.routine is ROUTINE:
            try:
                install_background_notifier()
            except (OSError, subprocess.CalledProcessError) as error:
                print(
                    f"Could not enable background routine notifications: {error}",
                    file=sys.stderr,
                )
        self.refresh()

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    def _build_ui(self):
        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(Adw.HeaderBar())

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        toolbar_view.set_content(scrolled)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(900)
        clamp.set_margin_top(24)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)

        root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)

        # --- Current time ---
        self.clock_label = Gtk.Label(label="--:--:--")
        self.clock_label.add_css_class("title-1")
        self.clock_label.set_halign(Gtk.Align.START)
        root_box.append(self.clock_label)

        self.date_label = Gtk.Label(label="")
        self.date_label.add_css_class("dim-label")
        self.date_label.set_halign(Gtk.Align.START)
        root_box.append(self.date_label)

        # --- Current task ---
        now_group = Adw.PreferencesGroup()
        now_group.set_title("Now")

        now_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        now_card.add_css_class("card")
        now_card.set_margin_top(6)
        now_card.set_margin_bottom(6)

        self.current_label = Gtk.Label(label="Nothing scheduled")
        self.current_label.add_css_class("title-2")
        self.current_label.set_halign(Gtk.Align.START)
        self.current_label.set_wrap(True)
        self.current_label.set_margin_top(12)
        self.current_label.set_margin_start(14)
        self.current_label.set_margin_end(14)
        now_card.append(self.current_label)

        self.detail_label = Gtk.Label(label="")
        self.detail_label.add_css_class("dim-label")
        self.detail_label.set_halign(Gtk.Align.START)
        self.detail_label.set_wrap(True)
        self.detail_label.set_margin_start(14)
        self.detail_label.set_margin_end(14)
        now_card.append(self.detail_label)

        self.progress = Gtk.ProgressBar()
        self.progress.set_valign(Gtk.Align.CENTER)
        self.progress.set_margin_top(6)
        self.progress.set_margin_bottom(12)
        self.progress.set_margin_start(12)
        self.progress.set_margin_end(12)
        now_card.append(self.progress)

        now_group.add(now_card)
        root_box.append(now_group)

        # --- Today's schedule ---
        self.today_group = Adw.PreferencesGroup()
        self.today_group.set_title("Today's Routine")

        self.today_list = Gtk.ListBox()
        self.today_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.today_list.add_css_class("boxed-list")
        self.today_group.add(self.today_list)
        root_box.append(self.today_group)

        clamp.set_child(root_box)
        scrolled.set_child(clamp)
        self.set_child(toolbar_view)

    def refresh(self) -> bool:
        now = datetime.now()
        today, current, nxt = resolve(now, self.routine)
        check_task_change(now, self.routine)

        self.clock_label.set_text(now.strftime("%H:%M:%S"))
        self.date_label.set_text(
            f"{calendar.day_name[now.weekday()]}, {now.strftime('%d %B %Y')}"
        )

        if current is None:
            self.current_label.set_text("Nothing scheduled")
            self.detail_label.set_text("No routine entries found")
            self.progress.set_fraction(0.0)
        else:
            self.current_label.set_text(current[1])
            if nxt is None:
                detail = f"Since {_format_time(current[0])} (yesterday)"
            else:
                detail = (
                    f"{_format_time(current[0])} – {_format_time(nxt[0])}"
                    f"  •  {_format_duration(nxt[0] - now)} left"
                    f"  •  Next: {nxt[1]} at {_format_time(nxt[0])}"
                )
                if nxt[0].date() != now.date():
                    detail = (
                        f"Since {_format_time(current[0])}"
                        f"  •  {_format_duration(nxt[0] - now)} left"
                        f"  •  Next: {nxt[1]} tomorrow at {_format_time(nxt[0])}"
                    )
            self.detail_label.set_text(detail)

            if nxt is not None and nxt[0] > current[0]:
                fraction = (now - current[0]) / (nxt[0] - current[0])
                self.progress.set_fraction(max(0.0, min(1.0, fraction)))
            else:
                self.progress.set_fraction(0.0)

        # Rebuild today's list only when the current/next slot changes,
        # so the 1s clock tick does not rebuild rows every second.
        list_key = (
            now.date(),
            current[0] if current else None,
            nxt[0] if nxt else None,
        )
        if list_key != self._list_key:
            self._list_key = list_key
            self._rebuild_today_list(now, today, current, nxt)

        return True

    def _rebuild_today_list(self, now, today, current, nxt):
        del nxt
        self.today_group.set_description(
            f"{calendar.day_name[now.weekday()]} — {len(today)} task(s)"
        )

        while (child := self.today_list.get_first_child()) is not None:
            self.today_list.remove(child)

        if not today:
            empty_row = Adw.ActionRow()
            empty_row.set_title("No routine scheduled today")
            self.today_list.append(empty_row)
            return

        for i, (start, task) in enumerate(today):
            if i + 1 < len(today):
                end_text = _format_time(today[i + 1][0])
            else:
                tomorrow = _entries_for(now.date() + timedelta(days=1), self.routine)
                end_text = _format_time(tomorrow[0][0]) if tomorrow else "--:--"

            row = Adw.ActionRow()
            row.set_title(GLib.markup_escape_text(task))
            row.set_subtitle(f"{_format_time(start)} – {end_text}")

            if current is not None and current == (start, task):
                badge = Gtk.Label(label="Now")
                badge.add_css_class("heading")
            elif start <= now:
                badge = Gtk.Label(label="Done")
                badge.add_css_class("dim-label")
            else:
                badge = Gtk.Label(label=_format_time(start))
                badge.add_css_class("dim-label")
            badge.set_valign(Gtk.Align.CENTER)
            row.add_suffix(badge)

            self.today_list.append(row)

    def _on_map(self, widget):
        widget.refresh()
        if self._timer_id is None:
            self._timer_id = GLib.timeout_add_seconds(1, self.refresh)

    def _on_unmap(self, widget):
        del widget
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None


if __name__ == "__main__":
    if sys.argv[1:] != ["--notify-check"]:
        raise SystemExit("Use --notify-check to run the routine notification check.")
    check_task_change()
