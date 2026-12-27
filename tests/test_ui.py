"""Tkinter UI behavior tests (ARCHITECTURE.md §7, §9.1)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from drone_tool import ui
from drone_tool.catalog import GOAL_PROFILES, SIZE_CATALOG, VTX_POWER_STEPS_MW
from drone_tool.models import DroneSize, Goal, WeightConstraint
from drone_tool.recommendations import recommend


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
    assert application.weight_var.get() == "Over 250 g"
    assert list(application.size_combo["values"]) == [SIZE_CATALOG[s]["label"] for s in DroneSize]
    assert list(application.goal_combo["values"]) == [GOAL_PROFILES[g]["label"] for g in Goal]
    assert application._vtx_labels == ["Auto"] + [str(v) for v in VTX_POWER_STEPS_MW if v != 0]
    assert list(application.weight_combo["values"]) == ["Sub 250 g (regulatory)", "Over 250 g"]


def test_parse_requirements_defaults(app):
    application, _ = app
    req = application._parse_requirements()
    assert req.size == DroneSize.INCH_5
    assert req.goal == Goal.FREESTYLE
    assert req.autonomy_min == pytest.approx(5.0)
    assert req.range_km == pytest.approx(1.0)
    assert req.payload_g == pytest.approx(0.0)
    assert req.vtx_power_mw is None
    assert req.weight_constraint == WeightConstraint.OVER_250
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


def test_parse_requirements_weight_constraint(app):
    application, _ = app
    _set_form(application, weight_var="Sub 250 g (regulatory)")
    req = application._parse_requirements()
    assert req.weight_constraint == WeightConstraint.SUB_250
    _set_form(application, weight_var="Over 250 g")
    req = application._parse_requirements()
    assert req.weight_constraint == WeightConstraint.OVER_250
    _set_form(application, weight_var="bad")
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
        weight_var="Over 250 g",
    )
    application.on_compute()
    dialogs.showerror.assert_not_called()
    assert application.status_var.get().startswith("Recommendation computed:")
    assert "INCH_5 / FREESTYLE" in application.status_var.get()
    report = application._last_report
    assert report != before
    assert "FPV DRONE CONCEPTION TOOL - RECOMMENDATION REPORT" in report
    assert "[Recommended components]" in report
    assert "DOABLE:" in report
    assert "Drone weight (estimated)" in report
    assert "[Mission requirements]" not in report
    assert "Battery" in report
    # Main view shows only the main report (no details); full report is stored for saving.
    main_text, details_text = application._split_report(report)
    assert application.result_text.get("1.0", "end-1c") == main_text
    assert "[Details]" not in application.result_text.get("1.0", "end-1c")
    assert application._last_report == report
    assert "[Details]" in report
    assert details_text.startswith("[Details]")
    # Details accordion hidden by default but contains details content.
    assert application._details_visible is False
    assert application.details_toggle.cget("text") == "Show details"
    assert "grid" not in application.details_frame.grid_info()  # hidden (grid_remove)
    assert application.details_text.get("1.0", "end-1c") == details_text
    assert "[Details]" in application.details_text.get("1.0", "end-1c")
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
    before = len(application.root.winfo_children())
    application.on_help()
    dialogs.showinfo.assert_not_called()
    # Opens an in-app Toplevel window (non-blocking).
    children = application.root.winfo_children()
    assert len(children) == before + 1
    win = children[-1]
    assert win.winfo_class() == "Toplevel"
    assert "Formula" in win.title() or "Help" in win.title()

    # Window shows formula content loaded from docs/FORMULAS.md.
    text_widgets = [w for w in win.winfo_children() if hasattr(w, "get")]
    # Some layouts nest widgets; search recursively.
    def all_descendants(widget):
        out = []
        for child in widget.winfo_children():
            out.append(child)
            out.extend(all_descendants(child))
        return out
    text_widgets = [w for w in all_descendants(win) if w.winfo_class() == "Text"]
    assert text_widgets, "Expected a Text widget in formulas help window"
    content = text_widgets[0].get("1.0", "end")
    assert "Formulas & Calibration" in content or "Nominal voltage" in content
    assert "docs/FORMULAS.md" in content
    assert "Opened formulas help window" in application.status_var.get()
    win.destroy()


def test_on_help_frozen_meipass(app, monkeypatch, tmp_path):
    application, dialogs = app
    frozen_docs = tmp_path / "docs"
    frozen_docs.mkdir()
    frozen_doc = frozen_docs / "FORMULAS.md"
    frozen_doc.write_text("# Frozen docs\n\nNominal voltage = 3.7 * cells", encoding="utf-8")
    monkeypatch.setattr(
        ui, "sys", SimpleNamespace(frozen=True, _MEIPASS=str(tmp_path))
    )
    assert ui.resource_path("docs", "FORMULAS.md") == frozen_doc

    before = len(application.root.winfo_children())
    application.on_help()
    dialogs.showinfo.assert_not_called()

    win = application.root.winfo_children()[-1]
    assert len(application.root.winfo_children()) == before + 1
    assert win.winfo_class() == "Toplevel"

    def all_descendants(widget):
        out = []
        for child in widget.winfo_children():
            out.append(child)
            out.extend(all_descendants(child))
        return out

    texts = [w for w in all_descendants(win) if w.winfo_class() == "Text"]
    assert texts
    content = texts[0].get("1.0", "end")
    assert "Frozen docs" in content
    assert "Nominal voltage" in content
    assert str(frozen_doc) in content
    assert "Opened formulas help window" in application.status_var.get()
    win.destroy()


def test_on_help_falls_back_to_dialog_when_doc_missing(app, monkeypatch, tmp_path):
    application, dialogs = app
    monkeypatch.setattr(ui, "resource_path", lambda *parts: tmp_path / "missing.md")
    before = len(application.root.winfo_children())
    application.on_help()
    # No blocking browser, no modal info box required: in-app window with fallback content.
    dialogs.showinfo.assert_not_called()

    children = application.root.winfo_children()
    assert len(children) == before + 1
    win = children[-1]
    assert win.winfo_class() == "Toplevel"

    def all_descendants(widget):
        out = []
        for child in widget.winfo_children():
            out.append(child)
            out.extend(all_descendants(child))
        return out

    texts = [w for w in all_descendants(win) if w.winfo_class() == "Text"]
    assert texts
    content = texts[0].get("1.0", "end")
    # Fallback must still be useful.
    assert "V_nominal = cells * 3.7 V" in content
    assert "T/W" in content
    assert "built-in summary" in application.status_var.get().lower() or "Opened formulas help window" in application.status_var.get()
    win.destroy()


def test_render_markdown_strips_syntax_and_formats_structures():
    sample = """# Main Title

## Section

### Subsection

This has **bold**, `code`, and *italic* plus [link](http://example.com).

- first bullet
- second bullet

| Name | Value | Unit |
| --- | ---: | --- |
| Voltage | 3.7 | V |
| Current | 10 | A |

```text
V = I * R
code line 2
```

Final paragraph.
"""
    rendered = ui.render_markdown(sample)
    assert rendered
    assert all(isinstance(item, tuple) and len(item) == 2 for item in rendered)

    lines = [line for line, _ in rendered]
    tags = [tag for _, tag in rendered]
    text = "\n".join(lines)

    # No visible markdown syntax markers in rendered content.
    for forbidden in ("```", "**", "`", "|"):
        assert forbidden not in text
    # No markdown heading markers at line starts.
    assert not any(line.startswith("# ") or line.startswith("## ") or line.startswith("### ") for line in lines)

    # Headings/content preserved.
    assert "Main Title" in lines
    assert "Section" in lines
    assert "Subsection" in lines
    assert "This has bold, code, and italic plus link." in lines
    assert any(line.startswith("• ") and "first bullet" in line for line in lines)
    assert any(line.startswith("• ") and "second bullet" in line for line in lines)
    assert "V = I * R" in lines
    assert "code line 2" in lines
    assert "Final paragraph." in lines

    # Tag coverage.
    assert "h1" in tags
    assert "h2" in tags
    assert "h3" in tags
    assert "body" in tags
    assert "bullet" in tags
    assert "code" in tags
    assert "table_header" in tags
    assert "table_row" in tags

    # Table is aligned with spaces and contains expected values.
    header_line = next(line for line, tag in rendered if tag == "table_header")
    row_lines = [line for line, tag in rendered if tag == "table_row"]
    assert "Name" in header_line and "Value" in header_line and "Unit" in header_line
    assert any("Voltage" in r and "3.7" in r and "V" in r for r in row_lines)
    assert any("Current" in r and "10" in r and "A" in r for r in row_lines)
    # alignment: same column positions means padded spaces present
    assert len(row_lines) >= 2
    val_col = header_line.index("Value")
    unit_col = header_line.index("Unit")
    assert row_lines[0][val_col:].startswith("3.7")
    assert row_lines[0][unit_col:].startswith("V")
    assert row_lines[1][val_col:].startswith("10")
    assert row_lines[1][unit_col:].startswith("A")


def test_on_help_renders_formulas_without_markdown_symbols(app):
    application, dialogs = app
    before = len(application.root.winfo_children())
    application.on_help()
    dialogs.showinfo.assert_not_called()

    win = application.root.winfo_children()[before]
    assert win.winfo_class() == "Toplevel"

    def all_descendants(widget):
        out = []
        for child in widget.winfo_children():
            out.append(child)
            out.extend(all_descendants(child))
        return out

    texts = [w for w in all_descendants(win) if w.winfo_class() == "Text"]
    assert texts
    text_widget = texts[0]
    content = text_widget.get("1.0", "end-1c")

    # Content from real docs is present.
    assert "Formulas & Calibration" in content
    assert "Nominal voltage" in content
    assert "Worked example" in content
    assert "Propeller tip speed" in content

    # No visible markdown syntax markers.
    for forbidden in ("```", "**", "`", "| ---"):
        assert forbidden not in content
    assert not any(line.lstrip().startswith("# ") for line in content.splitlines())
    assert not any(line.lstrip().startswith("## ") for line in content.splitlines())
    assert not any(line.lstrip().startswith("### ") for line in content.splitlines())
    # Pipe table delimiters should be gone from rendered table rows.
    assert not any(line.strip().startswith("|") and line.strip().endswith("|") for line in content.splitlines())

    # Styled tags configured on the help Text widget.
    configured_tags = set(text_widget.tag_names())
    for tag in ("h1", "h2", "h3", "body", "code", "bullet", "table_header", "table_row", "blank"):
        assert tag in configured_tags
        # ensure tag has some configuration (font/background/spacing/etc.)
        assert text_widget.tag_configure(tag)

    # Actual rendered content uses key tags.
    assert text_widget.tag_ranges("h1")
    assert text_widget.tag_ranges("h2")
    assert text_widget.tag_ranges("table_header")
    assert text_widget.tag_ranges("table_row")

    win.destroy()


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
    # Details accordion is collapsed/reset too.
    assert application._details_visible is False
    assert application.details_toggle.cget("text") == "Show details"
    assert "grid" not in application.details_frame.grid_info()
    assert "[Details]" not in application.result_text.get("1.0", "end-1c")
    dialogs.showerror.assert_not_called()


def test_toggle_details_show_hide(app):
    application, dialogs = app
    application.on_compute()
    dialogs.showerror.assert_not_called()

    main_text, details_text = application._split_report(application._last_report)
    assert details_text.startswith("[Details]")

    # Initially hidden
    assert application._details_visible is False
    assert application.details_toggle.cget("text") == "Show details"
    assert "grid" not in application.details_frame.grid_info()
    assert application.result_text.get("1.0", "end-1c") == main_text

    # Show details
    application._toggle_details()
    assert application._details_visible is True
    assert application.details_toggle.cget("text") == "Hide details"
    assert application.details_frame.grid_info()  # gridded/visible
    assert application.details_text.get("1.0", "end-1c") == details_text
    assert "[Details]" in application.details_text.get("1.0", "end-1c")

    # Hide details again
    application._toggle_details()
    assert application._details_visible is False
    assert application.details_toggle.cget("text") == "Show details"
    assert "grid" not in application.details_frame.grid_info()
    # Main report unchanged and still no details section
    assert application.result_text.get("1.0", "end-1c") == main_text
    assert "[Details]" not in application.result_text.get("1.0", "end-1c")


def test_split_report_helper_and_format_consistency(app):
    application, _ = app
    application.on_compute()
    full = application._last_report
    main, details = application._split_report(full)

    # Helper is pure/static and consistent with model methods.
    assert ui.App._split_report(full) == (main, details)
    rec = recommend(application._parse_requirements())
    assert full == rec.format_report()
    assert main == rec.format_main_report()
    assert details == rec.format_details()

    assert "DOABLE:" in main
    assert "[Recommended components]" in main
    assert "[Performance estimate]" in main
    assert "[Warnings / advice]" in main
    assert "[Notes]" in main
    assert "[Details]" not in main

    assert details.startswith("[Details]")
    assert "No-load RPM" in details
    assert "->" in details  # rationale lines present
    # Rejoining preserves key content and section order.
    assert full.index("[Performance estimate]") < full.index("[Details]") < full.index("[Warnings / advice]")
