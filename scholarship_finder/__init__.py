"""Scholarship Finder services. Importing this package does not start the app."""
import os
import sys
from pathlib import Path

_venv_site = Path(__file__).resolve().parent.parent / ".venv" / "lib" / "python3.14" / "site-packages"
if _venv_site.is_dir() and str(_venv_site) not in sys.path:
    sys.path.append(str(_venv_site))
