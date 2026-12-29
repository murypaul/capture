"""Un second client X : ce qu'un autre programme recevrait en collant. Sort le PNG sur la sortie standard."""
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

presse = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
contenu = presse.wait_for_contents(Gdk.atom_intern("image/png", False))
if contenu is None or contenu.get_length() <= 0:
    sys.exit(3)
sys.stdout.buffer.write(contenu.get_data())
