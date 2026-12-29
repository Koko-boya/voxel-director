"""Voxel Director, host side. Standard library only (Python 3.9 or newer); the same modules are imported inside Blender."""
from pathlib import Path

VERSION = "0.1.0-rc.1"
SCRIPTS = Path(__file__).resolve().parents[1]
SKILL = SCRIPTS.parent
ASSETS = SKILL / "assets"


class UserError(Exception):
    """Something the creator can fix. The CLI prints the text without a traceback."""

    def __init__(self, message, fix="", code=2):
        super().__init__(message)
        self.fix, self.code = fix, code
