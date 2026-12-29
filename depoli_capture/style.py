"""Gris de Dépoli, quel que soit le thème du système. Ne touche que ce programme."""
from gi.repository import Gdk, Gtk

CSS = b"""
.depoli, .depoli * { font-family: "DejaVu Sans"; font-size: 13px; text-shadow: none; -gtk-icon-shadow: none; }
window.depoli, dialog.depoli, .depoli.vignette, .depoli .dialog-vbox, .depoli .dialog-action-box {
  background-color: #262626; color: #ededed; }
.depoli label { color: #ededed; }
.depoli label.discret { color: #b8b8b8; }
.depoli .barre { background-color: #262626; padding: 0 8px; min-height: 47px; }
.depoli .barre.haut { border-bottom: 1px solid #464646; }
.depoli .barre.bas { border-top: 1px solid #464646; }
.depoli button {
  background-image: none; background-color: transparent; color: #ededed; box-shadow: none; outline-color: #d0d0d0;
  border: 1px solid transparent; border-radius: 7px; padding: 0 6px; min-height: 32px; min-width: 0; }
.depoli button:hover { background-color: #383838; }
.depoli button:disabled, .depoli button:disabled label {
  color: #6e6e6e; background-color: transparent; border-color: transparent; }
.depoli button.picto { padding: 0; min-width: 30px; }
.depoli button.actif, .depoli button.actif:hover { background-color: #d0d0d0; color: #1a1a1a; }
.depoli button.actif label { color: #1a1a1a; }
.depoli button.plein { background-color: #383838; }
.depoli button.plein:hover { background-color: #464646; }
.depoli button.gras label { font-weight: bold; }
.depoli button.italique label { font-family: "DejaVu Serif"; font-style: italic; }
.depoli button.police-serif label { font-family: "DejaVu Serif"; }
.depoli button.police-fixe label { font-family: "DejaVu Sans Mono"; }
.depoli .segments { background-color: #1e1e1e; border-radius: 8px; }
.depoli .separateur { background-color: #464646; min-width: 1px; margin: 12px 5px; }
.depoli .barre.bas .separateur { margin: 12px 2px; }
.depoli viewport { background-color: transparent; }
.depoli button.nuance { padding: 0; min-width: 26px; min-height: 26px; }
.depoli scale { padding: 0 6px; min-height: 22px; }
.depoli entry {
  background-image: none; background-color: #1e1e1e; color: #ededed; border: 1px solid #464646; border-radius: 6px;
  box-shadow: none; min-height: 24px; min-width: 0; padding: 0 4px; caret-color: #ededed; }
.depoli entry:focus { border-color: #d0d0d0; }
.depoli entry selection { background-color: #d0d0d0; color: #1a1a1a; }
.depoli scale trough { background-image: none; background-color: #464646; border: none; min-height: 3px; }
.depoli scale highlight { background-image: none; background-color: #d0d0d0; border: none; }
.depoli scale slider {
  background-image: none; background-color: #d0d0d0; border: none; box-shadow: none;
  min-width: 13px; min-height: 13px; margin: -5px; border-radius: 7px; }
popover.depoli, popover.depoli.background {
  background-color: #262626; border: 1px solid #464646; border-radius: 9px; padding: 9px; box-shadow: none; }
.depoli.vignette { padding: 0; }
tooltip, tooltip.background { background-color: #1e1e1e; border: 1px solid #464646; }
tooltip label { color: #ededed; }
"""

_pose = False


def poser():
    global _pose
    if _pose:
        return
    _pose = True
    reglages = Gtk.Settings.get_default()
    reglages.set_property("gtk-theme-name", "Adwaita")
    reglages.set_property("gtk-application-prefer-dark-theme", True)
    source = Gtk.CssProvider()
    source.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), source,
                                             Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)


def classes(widget, *noms):
    for n in noms:
        widget.get_style_context().add_class(n)
    return widget
