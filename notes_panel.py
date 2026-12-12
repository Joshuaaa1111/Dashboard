import os
from gi.repository import Gtk, GLib


class NotesPanel(Gtk.Revealer):

    def __init__(self, file_path: str, **kwargs):
        super().__init__(**kwargs)
        self.file_path = file_path
        self._save_timer_id = None

        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        self.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self.set_reveal_child(False)

        self._build_ui()
        self.load()
        self.buffer.connect("changed", self._on_buffer_changed)

    def _build_ui(self):
        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        container.set_margin_top(8)
        container.set_margin_bottom(12)
        container.set_margin_start(12)
        container.set_margin_end(12)
        container.add_css_class("card")

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        header.set_margin_top(8)
        header.set_margin_start(10)
        header.set_margin_end(6)

        title = Gtk.Label(label="Quick Notes")
        title.set_xalign(0)
        title.set_hexpand(True)
        title.add_css_class("heading")
        header.append(title)

        close_btn = Gtk.Button.new_from_icon_name("window-close-symbolic")
        close_btn.add_css_class("flat")
        close_btn.set_tooltip_text("Close Notes")
        close_btn.connect("clicked", self._close_notes)
        header.append(close_btn)

        container.append(header)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)

        self.text_view = Gtk.TextView()
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD)
        self.text_view.set_top_margin(6)
        self.text_view.set_bottom_margin(8)
        self.text_view.set_left_margin(10)
        self.text_view.set_right_margin(10)

        self.buffer = self.text_view.get_buffer()
        scrolled.set_child(self.text_view)
        container.append(scrolled)

        self.set_child(container)

    def toggle(self):
        self.set_reveal_child(not self.get_reveal_child())

    def _close_notes(self, button):
        del button
        self.set_reveal_child(False)

    def load(self):
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                self.buffer.set_text(f.read())
        except FileNotFoundError:
            pass
        except OSError as e:
            print(f"Failed to load notes: {e}")

    def _on_buffer_changed(self, buffer):
        del buffer
        if self._save_timer_id is not None:
            GLib.source_remove(self._save_timer_id)
        self._save_timer_id = GLib.timeout_add(300, self._flush_to_disk)

    def _flush_to_disk(self):
        self._save_timer_id = None
        start = self.buffer.get_start_iter()
        end = self.buffer.get_end_iter()
        text = self.buffer.get_text(start, end, True)
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            print(f"Failed to save notes: {e}")
        return GLib.SOURCE_REMOVE