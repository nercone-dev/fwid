from .versions import FWIDBase, FWID1, FWID1Format

# The latest version. Code that must keep one version's behaviour across
# releases should name that version (FWID1, FWID1Format) instead.
FWID = FWID1
FWIDFormat = FWID1Format

__all__ = ["FWIDBase", "FWID1", "FWID1Format", "FWID", "FWIDFormat"]
