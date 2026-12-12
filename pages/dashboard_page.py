import shlex
import subprocess
from gi.repository import Gtk, Adw, Pango

DEFAULT_APPS = [
    {
        "name": "Ghostty",
        "desc": "Ghostty shell",
        "cmd": "ghostty +new-window",
        "icon": "utilities-terminal",
    },
    {
        "name": "Firefox",
        "desc": "Firefox web browser",
        "cmd": "firefox",
        "icon": "firefox",
    },
    {
        "name": "Btop",
        "desc": "Btop resource usage",
        "cmd": "kitty btop",
        "icon": "utilities-system-monitor",
    },
    {
        "name": "Note Taker",
        "desc": "Personal note taking app",
        "cmd": "/home/joshua/Documents/NoteTaker/.venv/bin/python3 /home/joshua/Documents/NoteTaker/main.py",
        "icon_path": "/home/joshua/Pictures/lebron.jpg",
    },
    {
        "name": "Stremio",
        "desc": "Streaming service",
        "cmd": "flatpak run com.stremio.Stremio",
        "icon_path": "/home/joshua/Pictures/lebron.jpg",
    },
    {
        "name": "Sober",
        "desc": "Roblox",
        "cmd": "flatpak run org.vinegarhq.Sober",
        "icon_path": "/home/joshua/Pictures/lebron.jpg",
    },
]


class DashboardPage(Adw.Bin):

    def __init__(self, apps=None, **kwargs):
        super().__init__(**kwargs)
        self.apps = apps if apps is not None else DEFAULT_APPS
        self._build_ui()

    def _build_ui(self):
        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(Adw.HeaderBar())

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        toolbar_view.set_content(scrolled)

        wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        wrapper.set_margin_top(24)
        wrapper.set_margin_bottom(24)
        wrapper.set_margin_start(24)
        wrapper.set_margin_end(24)
        scrolled.set_child(wrapper)

        flow_box = Gtk.FlowBox()
        flow_box.set_valign(Gtk.Align.FILL)
        flow_box.set_max_children_per_line(3)
        flow_box.set_min_children_per_line(1)
        flow_box.set_row_spacing(20)
        flow_box.set_column_spacing(20)
        flow_box.set_selection_mode(Gtk.SelectionMode.NONE)
        flow_box.set_homogeneous(False)
        flow_box.set_halign(Gtk.Align.FILL)
        wrapper.append(flow_box)

        for app_info in self.apps:
            card = self._create_app_card(
                name=app_info["name"],
                description=app_info.get("desc", ""),
                icon_name=app_info.get("icon"),
                icon_path=app_info.get("icon_path"),
            )
            def launch_app(button, cmd=app_info["cmd"]):
                del button
                self._launch_app(cmd)

            card.connect("clicked", launch_app)
            flow_box.append(card)

        self.set_child(toolbar_view)

    def _create_app_card(self, name, description, icon_name=None, icon_path=None):
        button = Gtk.Button()
        button.add_css_class("card")
        button.set_size_request(180, 180)
        button.set_halign(Gtk.Align.CENTER)
        button.set_valign(Gtk.Align.CENTER)
        button.set_tooltip_text(f"{name} — {description}".strip(" —"))

        card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card_box.set_valign(Gtk.Align.CENTER)
        card_box.set_halign(Gtk.Align.CENTER)
        card_box.set_hexpand(True)
        card_box.set_vexpand(True)

        icon_widget = self._build_icon(button, name, icon_name, icon_path)
        card_box.append(icon_widget)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        card_box.append(spacer)

        name_label = Gtk.Label(label=name)
        name_label.add_css_class("heading")
        name_label.set_ellipsize(Pango.EllipsizeMode.END)
        card_box.append(name_label)

        button.set_child(card_box)
        return button

    def _build_icon(self, widget, name, icon_name, icon_path):
        if icon_path:
            try:
                img = Gtk.Image.new_from_file(icon_path)
                img.set_pixel_size(48)
                return img
            except Exception as e:
                print(f"Failed to load icon file '{icon_path}': {e}")

        if icon_name:
            theme = Gtk.IconTheme.get_for_display(widget.get_display())
            if theme.has_icon(icon_name):
                img = Gtk.Image.new_from_icon_name(icon_name)
                img.set_pixel_size(48)
                return img

        fallback = Gtk.Label(label=name)
        fallback.add_css_class("title-3")
        return fallback

    def _launch_app(self, cmd: str):
        try:
            subprocess.Popen(shlex.split(cmd), start_new_session=True)
            print(f"Launched: {cmd}")
        except Exception as e:
            print(f"Failed to launch '{cmd}': {e}")