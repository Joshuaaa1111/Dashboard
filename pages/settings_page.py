import json
from pathlib import Path
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gdk, Gio


DEFAULT_SETTINGS = {
    "aesthetic": {
        "background_image": "",
        "theme_color": "#c75162",
    },
    "misc": {
        "night_time_hour": 21,
    },
}


class SettingsPage(Adw.Bin):
    def __init__(self, on_css_changed=None):
        super().__init__()
        self.on_css_changed = on_css_changed

        # Save to ~/.config/personal-dashboard/settings.json
        config_dir = Path(GLib.get_user_config_dir()) / "com.joshua.dashboard"
        config_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = config_dir / "settings.json"

        self.settings = self._load_settings()
        self._build_ui()

    def _load_settings(self):
        if not self.config_path.exists():
            return json.loads(json.dumps(DEFAULT_SETTINGS))
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            return {
                "aesthetic": DEFAULT_SETTINGS["aesthetic"] | loaded.get("aesthetic", {}),
                "misc": DEFAULT_SETTINGS["misc"] | loaded.get("misc", {}),
            }
        except (json.JSONDecodeError, OSError):
            return json.loads(json.dumps(DEFAULT_SETTINGS))

    def _save_settings(self):
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=4)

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

        # --- Header ---
        title_label = Gtk.Label(label="Settings")
        title_label.add_css_class("title-1")
        title_label.set_halign(Gtk.Align.START)
        root_box.append(title_label)

        # --- Aesthetics Section ---
        aesthetics_group = Adw.PreferencesGroup()
        aesthetics_group.set_title("Aesthetics")

        # 1. Background Image Row
        self.bg_row = Adw.ActionRow()
        self.bg_row.set_title("Background Image")
        current_bg = self.settings["aesthetic"]["background_image"]
        self.bg_row.set_subtitle(Path(current_bg).name if current_bg else "None selected")

        bg_btn_box = Gtk.Box(spacing=6)
        bg_btn_box.set_valign(Gtk.Align.CENTER)

        choose_btn = Gtk.Button(label="Choose…")
        choose_btn.connect("clicked", self._on_choose_bg_clicked)

        clear_btn = Gtk.Button(icon_name="edit-clear-symbolic")
        clear_btn.set_tooltip_text("Clear background image")
        clear_btn.connect("clicked", self._on_clear_bg_clicked)

        bg_btn_box.append(choose_btn)
        bg_btn_box.append(clear_btn)
        self.bg_row.add_suffix(bg_btn_box)
        aesthetics_group.add(self.bg_row)

        # 2. Theme Color Row
        color_row = Adw.ActionRow()
        color_row.set_title("Theme Color")
        color_row.set_subtitle("Accent color applied via CSS")

        color_btn_box = Gtk.Box(spacing=6)
        color_btn_box.set_valign(Gtk.Align.CENTER)

        rgba = Gdk.RGBA()
        rgba.parse(self.settings["aesthetic"]["theme_color"])

        color_dialog = Gtk.ColorDialog()
        self.color_btn = Gtk.ColorDialogButton(dialog=color_dialog)
        self.color_btn.set_rgba(rgba)
        self.color_btn.connect("notify::rgba", self._on_color_changed)

        reset_color_btn = Gtk.Button(icon_name="edit-undo-symbolic")
        reset_color_btn.set_tooltip_text("Reset to default theme color")
        reset_color_btn.connect("clicked", self._on_reset_color_clicked)

        color_btn_box.append(self.color_btn)
        color_btn_box.append(reset_color_btn)
        color_row.add_suffix(color_btn_box)
        aesthetics_group.add(color_row)

        root_box.append(aesthetics_group)

        # --- Miscellaneous Section ---
        misc_group = Adw.PreferencesGroup()
        misc_group.set_title("Miscellaneous")
        misc_group.set_description("Additional settings")

        # 3. Night Time Mode Row (Adw.SpinRow requires Libadwaita 1.4+)
        self.night_row = Adw.SpinRow.new_with_range(0, 24, 1)
        self.night_row.set_title("Night Time Mode")
        self.night_row.set_subtitle("Start hour in 24-hour format (default 21)")
        self.night_row.set_value(self.settings["misc"]["night_time_hour"])
        self.night_row.connect("notify::value", self._on_night_hour_changed)

        misc_group.add(self.night_row)
        root_box.append(misc_group)

        clamp.set_child(root_box)
        scrolled.set_child(clamp)
        self.set_child(scrolled)

    # --- Handlers ---
    def _on_choose_bg_clicked(self, _btn):
        dialog = Gtk.FileDialog()
        filter_img = Gtk.FileFilter()
        filter_img.set_name("Images")
        filter_img.add_mime_type("image/png")
        filter_img.add_mime_type("image/jpeg")
        filter_img.add_mime_type("image/webp")

        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filter_img)
        dialog.set_filters(filters)

        dialog.open(self.get_root(), None, self._on_bg_file_selected)

    def _on_bg_file_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            path = file.get_path()
            self.settings["aesthetic"]["background_image"] = path
            self.bg_row.set_subtitle(Path(path).name)
            self._save_settings()
            if self.on_css_changed:
                self.on_css_changed(self.settings["aesthetic"])
        except GLib.Error:
            pass  # User cancelled the dialog

    def _on_clear_bg_clicked(self, _btn):
        self.settings["aesthetic"]["background_image"] = ""
        self.bg_row.set_subtitle("None selected")
        self._save_settings()
        if self.on_css_changed:
            self.on_css_changed(self.settings["aesthetic"])

    def _on_color_changed(self, btn, _pspec):
        rgba = btn.get_rgba()
        hex_color = "#{:02x}{:02x}{:02x}".format(
            round(rgba.red * 255),
            round(rgba.green * 255),
            round(rgba.blue * 255),
        )
        self.settings["aesthetic"]["theme_color"] = hex_color
        self._save_settings()
        if self.on_css_changed:
            self.on_css_changed(self.settings["aesthetic"])

    def _on_reset_color_clicked(self, _btn):
        default_hex = DEFAULT_SETTINGS["aesthetic"]["theme_color"]
        rgba = Gdk.RGBA()
        rgba.parse(default_hex)
        # Updating the button triggers _on_color_changed automatically
        self.color_btn.set_rgba(rgba)

    def _on_night_hour_changed(self, row, _pspec):
        self.settings["misc"]["night_time_hour"] = int(row.get_value())
        self._save_settings()
