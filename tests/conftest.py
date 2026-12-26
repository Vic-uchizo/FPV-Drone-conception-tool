"""Shared fixtures for the FPV Drone Conception Tool test suite."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="session")
def _tk_session_root():
    """Create one withdrawn Tk root for the whole test session (headless-safe)."""
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    yield tk, root
    try:
        root.destroy()
    except tk.TclError:
        pass


@pytest.fixture
def tk_root(_tk_session_root):
    """Return a fresh withdrawn Tk window per test, or skip if no display."""
    tk, session_root = _tk_session_root
    try:
        window = tk.Toplevel(session_root)
        window.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


@pytest.fixture
def app(tk_root):
    """Construct the Tkinter App with all modal dialogs mocked (never blocks)."""
    from types import SimpleNamespace

    from drone_tool import ui

    with (
        patch.object(ui.messagebox, "showerror") as showerror,
        patch.object(ui.messagebox, "showinfo") as showinfo,
        patch.object(ui.messagebox, "showwarning") as showwarning,
        patch.object(ui.filedialog, "asksaveasfilename", return_value="") as asksaveasfilename,
        patch.object(ui.webbrowser, "open") as webopen,
    ):
        dialogs = SimpleNamespace(
            showerror=showerror,
            showinfo=showinfo,
            showwarning=showwarning,
            asksaveasfilename=asksaveasfilename,
            webopen=webopen,
        )
        application = ui.App(tk_root)
        yield application, dialogs
