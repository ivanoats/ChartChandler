"""Checkout and package boundaries shared with standard-library-only recovery."""
from pathlib import Path

_RESOURCES = Path(__file__).resolve().with_name("resources")
INSTALLED = _RESOURCES.is_dir()
ROOT = _RESOURCES if INSTALLED else Path(__file__).resolve().parents[3]
# Installed package data may be read-only. Keep local ledgers in the caller's workspace.
WORKSPACE = Path.cwd() if INSTALLED else ROOT


def require_web_workspace():
    if INSTALLED:
        raise ValueError("Web rendering and browser checks require the source checkout. "
                         "Follow the README quickstart to install pnpm dependencies and Chromium.")
