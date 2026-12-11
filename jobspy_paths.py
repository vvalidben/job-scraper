"""Separate writable workspace data from bundled application resources."""
import os
import sys
from pathlib import Path

RESOURCE_DIR = Path(__file__).resolve().parent
BASE = (Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'JobSpy Studio'
        if getattr(sys, 'frozen', False) else RESOURCE_DIR)
BASE.mkdir(parents=True, exist_ok=True)
