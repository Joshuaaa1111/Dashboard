# pages/info_page.py
from gi.repository import Gtk, Adw


class InfoPage(Adw.Bin):

    def __init__(self, title_text: str, description_text: str, **kwargs):
        super().__init__(**kwargs)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(Adw.HeaderBar())

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content_box.set_valign(Gtk.Align.CENTER)
        content_box.set_halign(Gtk.Align.CENTER)

        title = Gtk.Label(label=title_text)
        title.add_css_class("title-1")

        desc = Gtk.Label(label=description_text)
        desc.add_css_class("dim-label")

        content_box.append(title)
        content_box.append(desc)
        toolbar_view.set_content(content_box)

        self.set_child(toolbar_view)