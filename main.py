import os
import sys
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib

from pathlib import Path

from notes_panel import NotesPanel

from pages.dashboard_page import DashboardPage
from pages.info_page import InfoPage
from pages.settings_page import SettingsPage
from pages.usage_page import UsagePage

APP_ID = "com.joshua.dashboard"


class MainWindow(Adw.ApplicationWindow):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.set_title("Dashboard")
        self.set_default_size(1100, 650)

        # static css
        self._load_custom_css()

        # dynamic css
        self.dynamic_css_provider = Gtk.CssProvider()
        display = self.get_display()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display,
                self.dynamic_css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1,
            )

        notes_path = os.path.join(
            GLib.get_user_config_dir(),
            APP_ID,
            "quick_notes.txt",
        )
        self.notes_panel = NotesPanel(notes_path)

        self.root_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.root_paned.set_wide_handle(True)
        self.set_content(self.root_paned)

        self._setup_pages()
        self._setup_sidebar()
        self._apply_dynamic_css(self.settings_page.settings["aesthetic"])

    def _load_custom_css(self):
        css_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "style.css",
        )
        if not os.path.exists(css_path):
            print(f"No style.css found at: {css_path}")
            return

        css_provider = Gtk.CssProvider()
        css_provider.load_from_path(css_path)
        display = self.get_display()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display,
                css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
            print(f"Loaded custom CSS from: {css_path}")

    def _apply_dynamic_css(self, aesthetic: dict):
        theme_color = aesthetic.get("theme_color", "#3584e4")
        bg_path = aesthetic.get("background_image", "")

        if bg_path and os.path.exists(bg_path):
            bg_uri = Path(bg_path).as_uri()
            bg_css = f"""
                toolbarview scrolledwindow viewport {{
                    background-image: url("{bg_uri}");
                    background-size: cover;
                    background-position: center;
                    background-repeat: no-repeat;
                }}
            """
        else:
            bg_css = """
                toolbarview scrolledwindow viewport {
                    background-image: none;
                }
            """

        css = f"""
            @define-color theme_base {theme_color};
            @define-color accent_bg_color @theme_base;
            @define-color accent_color @theme_base;

            :root {{
                --muted-pink: @theme_base;
                --card-background: alpha(@theme_base, 0.9);
                --card-background-hover: alpha(shade(@theme_base, 0.92), 0.66);
                --muted-pink-border: mix(@theme_base, #ffffff, 0.45);
                --card-glow: alpha(mix(@theme_base, #ffffff, 0.25), 0.62);
            }}

            {bg_css}
        """
        self.dynamic_css_provider.load_from_string(css)

    def _setup_pages(self):
        self.view_stack = Adw.ViewStack()
        self.root_paned.set_end_child(self.view_stack)
        self.root_paned.set_resize_end_child(True)
        self.root_paned.set_shrink_end_child(True)

        self.settings_page = SettingsPage(on_css_changed=self._apply_dynamic_css)

        self.pages = [
            ("dashboard", "Dashboard", DashboardPage()),
            ("usage", "Usage", UsagePage()),
            (
                "applications",
                "Applications",
                InfoPage(
                    "Applications Management",
                    "Manage installed apps and shortcuts here.",
                ),
            ),
            (
                "stats",
                "System Stats",
                InfoPage(
                    "System Statistics",
                    "CPU, Memory, and Disk usage monitors will go here.",
                ),
            ),
            (
                "settings",
                "Settings",
                SettingsPage(on_css_changed=self._load_custom_css),
            ),
        ]

        for name, title, page_widget in self.pages:
            stack_page = self.view_stack.add_named(page_widget, name)
            stack_page.set_title(title)

    def _setup_sidebar(self):
        sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sidebar_box.add_css_class("background")

        sidebar_header = Adw.HeaderBar()
        sidebar_header.set_show_title(False)
        sidebar_header.set_show_end_title_buttons(False)

        notes_toggle_btn = Gtk.Button.new_from_icon_name("document-edit-symbolic")
        notes_toggle_btn.set_tooltip_text("Toggle Quick Notes")
        notes_toggle_btn.connect("clicked", self._toggle_notes)
        sidebar_header.pack_end(notes_toggle_btn)

        sidebar_box.append(sidebar_header)

        sidebar_paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        sidebar_paned.set_wide_handle(True)
        sidebar_paned.set_vexpand(True)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)

        self.list_box = Gtk.ListBox()
        self.list_box.add_css_class("navigation-sidebar")
        self.list_box.set_margin_top(12)
        self.list_box.set_margin_bottom(12)
        self.list_box.set_margin_start(12)
        self.list_box.set_margin_end(12)
        self.list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)

        for name, title, page_widget in self.pages:
            row = Adw.ActionRow(title=title)
            row.set_name(name)
            row.set_tooltip_text(page_widget.__class__.__name__)
            self.list_box.append(row)

        self.list_box.connect("row-selected", self._on_nav_row_selected)
        scrolled.set_child(self.list_box)

        sidebar_paned.set_start_child(scrolled)
        sidebar_paned.set_resize_start_child(True)
        sidebar_paned.set_shrink_start_child(False)

        sidebar_paned.set_end_child(self.notes_panel)
        sidebar_paned.set_resize_end_child(True)
        sidebar_paned.set_shrink_end_child(False)
        sidebar_paned.set_position(380)

        sidebar_box.append(sidebar_paned)

        self.root_paned.set_start_child(sidebar_box)
        self.root_paned.set_resize_start_child(True)
        self.root_paned.set_shrink_start_child(False)
        self.root_paned.set_position(260)

        first_row = self.list_box.get_row_at_index(0)
        if first_row:
            self.list_box.select_row(first_row)

    def _toggle_notes(self, button):
        del button
        self.notes_panel.toggle()

    def _on_nav_row_selected(self, list_box, row):
        del list_box
        if row is not None:
            idx = row.get_index()
            if 0 <= idx < len(self.pages):
                page_name = self.pages[idx][0]
                self.view_stack.set_visible_child_name(page_name)


def on_activate(app):
    win = MainWindow(application=app)
    win.present()


def main():
    style_manager = Adw.StyleManager.get_default()
    style_manager.set_color_scheme(Adw.ColorScheme.PREFER_DARK)

    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", on_activate)
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())