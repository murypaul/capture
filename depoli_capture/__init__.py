"""Dépoli Capture : tracer une zone, la coller."""
import os
import sys
import time

__version__ = "0.2.0"


def trace(evenement, *details):
    """Jalons datés sur la sortie d'erreur, si DEPOLI_CAPTURE_TRACE est posé (mesures et essais)."""
    if os.environ.get("DEPOLI_CAPTURE_TRACE"):
        print("trace", evenement, int(time.time() * 1000), *details, file=sys.stderr, flush=True)
