"""Tkinter UI behavior tests (ARCHITECTURE.md §7, §9.1)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from drone_tool import ui
from drone_tool.catalog import GOAL_PROFILES, SIZE_CATALOG, VTX_POWER_STEPS_MW
from drone_tool.models import DroneSize, Goal


def _set_form(app, **values):
    for key, value in values.items():
        getattr(app, key).set(value)


def test_window_configuration_and_defaults(app):
    application, dialogs = app
    assert application.root.title() == ui.APP_TITLE
    # Withdrawn Tk windows defer the reported geometry until mapped; minsize is authoritative.
    assert application.root.minsize() == (ui.APP_MIN_W, ui.APP_MIN_H)
    assert application.result_text.cget("state") == "disabled"
    assert application.status_var.get() == "Ready."
    assert "FPV Drone Conception Tool" in application._last_report
    assert application.size_var.get() == SIZE_CATALOG[DroneSize.INCH_5]["label"]
    assert application.goal_var.get() == GOAL_PROFILES[Goal.FREESTYLE]["label"]
    assert application.autonomy_var.get() == "5"
    assert application.range_var.get() == "1.0"
    assert application.payload_var.get() == "0"
    assert application.vtx_var.get() == "Auto"
    assert list(application.size_combo["values"]) == [SIZE_CATALOG[s]["label"] for s in DroneSize]
    assert list(application.goal_combo["values"]) == [GOAL_PROFILES[g]["label"] for g in Goal]
    assert application._vtx_labels == ["Auto"] + [str(v) for v in VTX_POWER_STEPS_MW if v != 0]


def test_parse_requirements_defaults(app):
    application, _ = app
    req = application._parse_requirements()
    assert req.size == DroneSize.INCH_5
    assert req.goal == Goal.FREESTYLE
    assert req.autonomy_min == pytest.approx(5.0)
    assert req.range_km == pytest.approx(1.0)
    assert req.payload_g == pytest.approx(0.0)
    assert req.vtx_power_mw is None
    assert req.motor_count == 4


@pytest.mark.parametrize("size", list(DroneSize))
@pytest.mark.parametrize("goal", list(Goal))
def test_parse_requirements_all_size_goal_labels(app, size, goal):
    application, _ = app
    _set_form(application, size_var=SIZE_CATALOG[size]["label"], goal_var=GOAL_PROFILES[goal]["label"])
    req = application._parse_requirements()
    assert req.size == size
    assert req.goal == goal


@pytest.mark.parametrize("raw,expected", [
    ("Auto", None),
    ("", None),
    ("0", 0),
    ("100", 100),
    ("600", 600),
    ("1000", 1000),
    ("1600", 1600),
])
def test_parse_requirements_vtx_valid(app, raw, expected):
    application, _ = app
    _set_form(application, vtx_var=raw)
    assert application._parse_requirements().vtx_power_mw == expected


@pytest.mark.parametrize("raw", ["250", "abc", "-100", "1200", "1.5"])
def test_parse_requirements_vtx_invalid(app, raw):
    application, _ = app
    _set_form(application, vtx_var=raw)
    with pytest.raises(ValueError):
        application._parse_requirements()


@pytest.mark.parametrize("field,value", [
    ("autonomy_var", ""),
    ("autonomy_var", "abc"),
    ("autonomy_var", "0"),
    ("autonomy_var", "-3"),
    ("autonomy_var", "61"),
    ("range_var", "-0.5"),
    ("range_var", "abc"),
    ("range_var", "101"),
    ("payload_var", "-5"),
    ("payload_var", "abc"),
    ("payload_var", "5001"),
])
def test_parse_requirements_invalid_numeric_inputs(app, field, value):
    application, _ = app
    _set_form(application, **{field: value})
    with pytest.raises(ValueError):
        application._parse_requirements()


@pytest.mark.parametrize("field,value", [
    ("size_var", "10 inch ultra"),
    ("size_var", ""),
    ("goal_var", "Speed"),
    ("goal_var", ""),
])
def test_parse_requirements_invalid_selections(app, field, value):
    application, _ = app
    _set_form(application, **{field: value})
    with pytest.raises(ValueError):
        application._parse_requirements()


def test_on_compute_updates_report_and_status(app):
    application, dialogs = app
    before = application._last_report
    _set_form(
        application,
        size_var=SIZE_CATALOG[DroneSize.INCH_5]["label"],
        goal_var=GOAL_PROFILES[Goal.FREESTYLE]["label"],
        autonomy_var="6",
        range_var="2.0",
        payload_var="100",
        vtx_var="Auto",
    )
    application.on_compute()
    dialogs.showerror.assert_not_called()
    assert application.status_var.get().startswith("Recommendation computed:")
    assert "INCH_5 / FREESTYLE" in application.status_var.get()
    report = application._last_report
    assert report != before
    assert "FPV DRONE CONCEPTION TOOL - RECOMMENDATION REPORT" in report
    assert "[Recommended components]" in report
    assert "Battery" in report
    assert application.result_text.get("1.0", "end-1c") == report
    # Color tags configured and applied
    tags = set(application.result_text.tag_names())
    assert {"warning", "ok", "header"}.issubset(tags)


def test_on_compute_invalid_input_shows_friendly_error(app):
    application, dialogs = app
    before = application._last_report
    _set_form(application, autonomy_var="-1")
    application.on_compute()
    assert dialogs.showerror.call_count == 1
    title, message = dialogs.showerror.call_args.args
    assert title == "Input / calculation error"
    assert "Target autonomy" in message
    assert application.status_var.get() == "Error: see message."
    assert application._last_report == before


def test_on_save_report_writes_utf8(app, tmp_path):
    application, dialogs = app
    application.on_compute()
    target = tmp_path / "recommendation.txt"
    dialogs.asksaveasfilename.return_value = str(target)
    application.on_save_report()
    dialogs.asksaveasfilename.assert_called_once()
    assert dialogs.asksaveasfilename.call_args.kwargs["defaultextension"] == ".txt"
    assert target.exists()
    assert target.read_text(encoding="utf-8") == application._last_report
    assert "Report saved" in application.status_var.get()


def test_on_save_report_cancel_does_not_write(app):
    application, dialogs = app
    application.on_compute()
    dialogs.asksaveasfilename.return_value = ""
    status = application.status_var.get()
    application.on_save_report()
    dialogs.showerror.assert_not_called()
    assert application.status_var.get() == status


def test_on_save_report_with_empty_report_shows_error(app):
    application, dialogs = app
    application._last_report = ""
    application.on_save_report()
    dialogs.showerror.assert_called_once()
    assert dialogs.showerror.call_args.args[0] == "Nothing to save"
    dialogs.asksaveasfilename.assert_not_called()


def test_on_help_resolves_docs_formulas(app):
    application, dialogs = app
    doc = ui.resource_path("docs", "FORMULAS.md")
    assert doc.is_absolute() and doc.exists()
    application.on_help()
    dialogs.webopen.assert_called_once_with(doc.as_uri())
    dialogs.showinfo.assert_not_called()
    assert "FORMULAS.md" in application.status_var.get()


def test_on_help_frozen_meipass(app, monkeypatch, tmp_path):
    application, dialogs = app
    frozen_docs = tmp_path / "docs"
    frozen_docs.mkdir()
    frozen_doc = frozen_docs / "FORMULAS.md"
    frozen_doc.write_text("# Frozen docs", encoding="utf-8")
    monkeypatch.setattr(
        ui, "sys", SimpleNamespace(frozen=True, _MEIPASS=str(tmp_path))
    )
    assert ui.resource_path("docs", "FORMULAS.md") == frozen_doc
    dialogs.webopen.reset_mock()
    application.on_help()
    dialogs.webopen.assert_called_once_with(frozen_doc.as_uri())


def test_on_help_falls_back_to_dialog_when_doc_missing(app, monkeypatch, tmp_path):
    application, dialogs = app
    monkeypatch.setattr(ui, "resource_path", lambda *parts: tmp_path / "missing.md")
    application.on_help()
    dialogs.webopen.assert_not_called()
    dialogs.showinfo.assert_called_once()
    assert dialogs.showinfo.call_args.args[0] == "Formulas & help"
    assert "Formulas documentation could not be opened" in dialogs.showinfo.call_args.args[1]


def test_on_reset_restores_defaults(app):
    application, dialogs = app
    _set_form(
        application,
        size_var=SIZE_CATALOG[DroneSize.WHOOP_65]["label"],
        goal_var=GOAL_PROFILES[Goal.RACING]["label"],
        autonomy_var="12",
        range_var="5",
        payload_var="250",
        vtx_var="600",
    )
    application.on_compute()
    report = application._last_report
    application.on_reset()
    assert application.size_var.get() == SIZE_CATALOG[DroneSize.INCH_5]["label"]
    assert application.goal_var.get() == GOAL_PROFILES[Goal.FREESTYLE]["label"]
    assert application.autonomy_var.get() == "5"
    assert application.range_var.get() == "1.0"
    assert application.payload_var.get() == "0"
    assert application.vtx_var.get() == "Auto"
    assert application._last_report != report
    assert "FPV Drone Conception Tool" in application._last_report
    assert application.status_var.get() == "Form reset to defaults."
    dialogs.showerror.assert_not_called()
