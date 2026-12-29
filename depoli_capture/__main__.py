import argparse
import os
import signal
import sys

from depoli_capture import __version__, textes, trace


def options(arguments=None):
    lecteur = argparse.ArgumentParser(prog="depoli-capture", description=textes.DESCRIPTION)
    modes = lecteur.add_mutually_exclusive_group()
    modes.add_argument("--zone", dest="mode", action="store_const", const="zone", help=textes.OPTION_ZONE)
    modes.add_argument("--ecran", dest="mode", action="store_const", const="ecran", help=textes.OPTION_ECRAN)
    modes.add_argument("--tout", dest="mode", action="store_const", const="tout", help=textes.OPTION_TOUT)
    lecteur.add_argument("--fichier", action="store_true", help=textes.OPTION_FICHIER)
    lecteur.add_argument("--version", action="version", version=__version__, help=textes.OPTION_VERSION)
    lecteur.set_defaults(mode="zone")
    return lecteur.parse_args(arguments)


def wayland():
    return os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def refuser_wayland():
    print(textes.WAYLAND, file=sys.stderr)
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gtk

    if Gtk.init_check([])[0]:
        from depoli_capture import style

        style.poser()
        fenetre = Gtk.Window(title=textes.NOM, resizable=False)
        style.classes(fenetre, "depoli")
        boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=18)
        boite.add(Gtk.Label(label=textes.WAYLAND))
        bouton = style.classes(Gtk.Button(label=textes.FERMER, halign=Gtk.Align.END), "plein")
        bouton.connect("clicked", lambda _b: Gtk.main_quit())
        boite.add(bouton)
        fenetre.add(boite)
        fenetre.connect("destroy", lambda _f: Gtk.main_quit())
        fenetre.show_all()
        trace("message-wayland")
        Gtk.main()
    return 2


def main(arguments=None):
    trace("debut")
    choix = options(arguments)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if wayland():
        return refuser_wayland()
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import GLib, Gtk

    GLib.set_prgname("depoli-capture")
    if not Gtk.init_check([])[0]:
        print(textes.PAS_AFFICHAGE, file=sys.stderr)
        return 1
    Gtk.Window.set_default_icon_name("depoli-capture")
    from depoli_capture.app import Application

    return Application(choix.mode, choix.fichier).lancer()


if __name__ == "__main__":
    sys.exit(main())
