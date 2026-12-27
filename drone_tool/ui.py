"""Tkinter GUI for the FPV drone conception tool."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from .catalog import GOAL_PROFILES, SIZE_CATALOG, VTX_POWER_STEPS_MW
from .models import DroneSize, Goal, MissionRequirements, WeightConstraint
from .recommendations import recommend


APP_TITLE = "FPV Drone Conception Tool"
APP_MIN_W = 820
APP_MIN_H = 600
APP_INIT_W = 1000
APP_INIT_H = 720

_INLINE_MARKUP = (("**", "strong"), ("`", "code"), ("*", "em"))


def resource_path(*parts: str) -> Path:
    """Resolve a resource path for both source runs and PyInstaller one-file bundles."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(getattr(sys, "_MEIPASS"))  # type: ignore[attr-defined]
    else:
        # project root (parent of drone_tool package)
        base = Path(__file__).resolve().parent.parent
    return base.joinpath(*parts)


def _parse_positive_float(raw: str, field_name: str, min_value: float = 0.0, min_exclusive: bool = False) -> float:
    text = (raw or "").strip()
    if text == "":
        raise ValueError(f"{field_name} is required.")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a number (got '{raw}').") from exc
    if min_exclusive:
        if value <= min_value:
            raise ValueError(f"{field_name} must be greater than {min_value}.")
    else:
        if value < min_value:
            raise ValueError(f"{field_name} must be {min_value} or greater.")
    return value


def _strip_inline_markdown(text: str) -> str:
    """Remove common inline Markdown markers while preserving plain text content."""
    import re

    s = text
    # Links: [label](url) -> label
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", s)
    # Bold/strong
    s = re.sub(r"\*\*([^*]+?)\*\*", r"\1", s)
    s = re.sub(r"__([^_]+?)__", r"\1", s)
    # Inline code
    s = re.sub(r"`([^`]+?)`", r"\1", s)
    # Italic (*text*) - avoid math like "a * b" by requiring non-space boundaries.
    s = re.sub(r"(?<!\S)\*([^*\n]+?)\*(?!\S)", r"\1", s)
    s = re.sub(r"(?<!\S)_([^_\n]+?)_(?!\S)", r"\1", s)
    # Remove stray leftover markers.
    s = s.replace("**", "").replace("`", "")
    return s.strip()


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return False
    inner = stripped.strip("|").strip()
    if not inner:
        return False
    import re

    return bool(re.fullmatch(r"[:\-\s|]+", stripped)) and "-" in stripped


def _parse_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [_strip_inline_markdown(cell.strip()) for cell in stripped.split("|")]


def render_markdown(text: str) -> list[tuple[str, str]]:
    """Convert Markdown to display lines tagged for the formulas window.

    Tags: h1, h2, h3, body, code, bullet, table_header, table_row, blank.
    No Markdown syntax markers are left in the returned line text.
    """
    lines_out: list[tuple[str, str]] = []
    raw_lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    in_code = False
    i = 0

    def add_blank_if_needed() -> None:
        if lines_out and lines_out[-1][1] != "blank":
            lines_out.append(("", "blank"))

    while i < len(raw_lines):
        raw = raw_lines[i]
        stripped = raw.strip()

        if stripped.startswith("```"):
            in_code = not in_code
            i += 1
            continue

        if in_code:
            # Preserve code content literally (no inline markdown stripping).
            lines_out.append((raw.rstrip("\n"), "code"))
            i += 1
            continue

        if not stripped:
            if lines_out and lines_out[-1][1] != "blank":
                lines_out.append(("", "blank"))
            i += 1
            continue

        # Markdown pipe table block
        if stripped.startswith("|") and stripped.endswith("|"):
            table_rows: list[list[str]] = []
            while i < len(raw_lines):
                row_stripped = raw_lines[i].strip()
                if not (row_stripped.startswith("|") and row_stripped.endswith("|")):
                    break
                if _is_table_separator(row_stripped):
                    i += 1
                    continue
                table_rows.append(_parse_table_row(row_stripped))
                i += 1
            if table_rows:
                col_count = max(len(r) for r in table_rows)
                for row in table_rows:
                    while len(row) < col_count:
                        row.append("")
                widths = [0] * col_count
                for row in table_rows:
                    for c, cell in enumerate(row):
                        widths[c] = max(widths[c], len(cell))
                for r_idx, row in enumerate(table_rows):
                    padded = [cell.ljust(widths[c]) for c, cell in enumerate(row)]
                    line_text = "  ".join(padded).rstrip()
                    tag = "table_header" if r_idx == 0 else "table_row"
                    lines_out.append((line_text, tag))
                lines_out.append(("", "blank"))
            continue

        # Headings
        if stripped.startswith("### "):
            add_blank_if_needed()
            lines_out.append((_strip_inline_markdown(stripped[4:]), "h3"))
            lines_out.append(("", "blank"))
            i += 1
            continue
        if stripped.startswith("## "):
            add_blank_if_needed()
            lines_out.append((_strip_inline_markdown(stripped[3:]), "h2"))
            lines_out.append(("", "blank"))
            i += 1
            continue
        if stripped.startswith("# "):
            add_blank_if_needed()
            lines_out.append((_strip_inline_markdown(stripped[2:]), "h1"))
            lines_out.append(("", "blank"))
            i += 1
            continue

        # Bullets
        if stripped.startswith("- ") or stripped.startswith("* "):
            lines_out.append(("• " + _strip_inline_markdown(stripped[2:]), "bullet"))
            i += 1
            continue

        # Normal prose
        lines_out.append((_strip_inline_markdown(stripped), "body"))
        i += 1

    # Trim trailing blanks
    while lines_out and lines_out[-1][1] == "blank":
        lines_out.pop()
    return lines_out or [("", "body")]


class App:
    """Main application window."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry(f"{APP_INIT_W}x{APP_INIT_H}")
        self.root.minsize(APP_MIN_W, APP_MIN_H)

        # Map labels to enum values for comboboxes
        self._size_label_to_enum = {v["label"]: k for k, v in SIZE_CATALOG.items()}
        self._goal_label_to_enum = {v["label"]: k for k, v in GOAL_PROFILES.items()}
        self._size_labels = [SIZE_CATALOG[k]["label"] for k in DroneSize]
        self._goal_labels = [GOAL_PROFILES[k]["label"] for k in Goal]
        self._vtx_labels = ["Auto"] + [str(v) for v in VTX_POWER_STEPS_MW if v != 0]
        self._weight_constraint_labels = ["Sub 250 g (regulatory)", "Over 250 g"]
        self._weight_label_to_enum = {
            "Sub 250 g (regulatory)": WeightConstraint.SUB_250,
            "Over 250 g": WeightConstraint.OVER_250,
        }

        self._last_report: str = ""
        self._build_ui()
        self._build_menu()
        self._reset_form()
        # Show an initial helpful message
        self._set_report(self._welcome_text())

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="Compute", command=self.on_compute)
        file_menu.add_command(label="Save report...", command=self.on_save_report)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="Formulas documentation", command=self.on_help)
        help_menu.add_command(label="About", command=self.on_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)

    def _build_ui(self) -> None:
        # Main container with padding
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill=tk.BOTH, expand=True)
        outer.columnconfigure(0, weight=0)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=1)

        title = ttk.Label(
            outer,
            text="FPV Drone Conception Tool",
            font=("TkDefaultFont", 14, "bold"),
        )
        title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        # Left: form
        form = ttk.LabelFrame(outer, text="Mission constraints", padding=10)
        form.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        form.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(form, text="Drone size:").grid(row=row, column=0, sticky="w", pady=4)
        self.size_var = tk.StringVar()
        self.size_combo = ttk.Combobox(
            form, textvariable=self.size_var, values=self._size_labels, state="readonly", width=28
        )
        self.size_combo.grid(row=row, column=1, sticky="ew", pady=4)
        row += 1

        ttk.Label(form, text="Goal:").grid(row=row, column=0, sticky="w", pady=4)
        self.goal_var = tk.StringVar()
        self.goal_combo = ttk.Combobox(
            form, textvariable=self.goal_var, values=self._goal_labels, state="readonly", width=28
        )
        self.goal_combo.grid(row=row, column=1, sticky="ew", pady=4)
        row += 1

        ttk.Label(form, text="Target autonomy (min):").grid(row=row, column=0, sticky="w", pady=4)
        self.autonomy_var = tk.StringVar()
        self.autonomy_entry = ttk.Spinbox(
            form, from_=0.5, to=60.0, increment=0.5, textvariable=self.autonomy_var, width=10
        )
        self.autonomy_entry.grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        ttk.Label(form, text="Target one-way range (km):").grid(row=row, column=0, sticky="w", pady=4)
        self.range_var = tk.StringVar()
        self.range_entry = ttk.Spinbox(
            form, from_=0.0, to=100.0, increment=0.1, textvariable=self.range_var, width=10
        )
        self.range_entry.grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        ttk.Label(form, text="Camera / payload (g):").grid(row=row, column=0, sticky="w", pady=4)
        self.payload_var = tk.StringVar()
        self.payload_entry = ttk.Spinbox(
            form, from_=0.0, to=5000.0, increment=5.0, textvariable=self.payload_var, width=10
        )
        self.payload_entry.grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        ttk.Label(form, text="VTX power (mW):").grid(row=row, column=0, sticky="w", pady=4)
        self.vtx_var = tk.StringVar()
        self.vtx_combo = ttk.Combobox(
            form, textvariable=self.vtx_var, values=self._vtx_labels, state="readonly", width=10
        )
        self.vtx_combo.grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        ttk.Label(form, text="Weight constraint:").grid(row=row, column=0, sticky="w", pady=4)
        self.weight_var = tk.StringVar()
        self.weight_combo = ttk.Combobox(
            form,
            textvariable=self.weight_var,
            values=self._weight_constraint_labels,
            state="readonly",
            width=28,
        )
        self.weight_combo.grid(row=row, column=1, sticky="ew", pady=4)
        row += 1

        # Buttons
        btn_frame = ttk.Frame(form)
        btn_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(14, 4))
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)

        self.compute_btn = ttk.Button(btn_frame, text="Compute recommendation", command=self.on_compute)
        self.compute_btn.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))

        self.save_btn = ttk.Button(btn_frame, text="Save report...", command=self.on_save_report)
        self.save_btn.grid(row=1, column=0, sticky="ew", padx=(0, 4))

        self.help_btn = ttk.Button(btn_frame, text="Formulas & help", command=self.on_help)
        self.help_btn.grid(row=1, column=1, sticky="ew", padx=(4, 0))

        self.reset_btn = ttk.Button(btn_frame, text="Reset", command=self.on_reset)
        self.reset_btn.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        # Hint
        hint = ttk.Label(
            form,
            text=(
                "Tip: set 'Auto' VTX to let the tool pick power\n"
                "from range/goal. Use 'Formulas & help' for\n"
                "the in-app formula justification."
            ),
            justify=tk.LEFT,
        )
        hint.grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=(12, 0))

        # Right: results
        result_frame = ttk.LabelFrame(outer, text="Recommendation / report", padding=6)
        result_frame.grid(row=1, column=1, sticky="nsew")
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=3)
        result_frame.rowconfigure(2, weight=1)

        self.result_text = tk.Text(
            result_frame,
            wrap=tk.WORD,
            font=("Consolas", 10),
            padx=8,
            pady=8,
        )
        self.result_text.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(result_frame, orient=tk.VERTICAL, command=self.result_text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.result_text.configure(yscrollcommand=scrollbar.set)

        # Color tags for warnings/ok
        self.result_text.tag_configure("warning", foreground="#b00020")
        self.result_text.tag_configure("ok", foreground="#0a6b2b")
        self.result_text.tag_configure("header", font=("Consolas", 10, "bold"))

        # Accordion for full details (hidden by default)
        self._details_visible = False
        self.details_toggle = ttk.Button(
            result_frame, text="Show details", command=self._toggle_details
        )
        self.details_toggle.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 2))

        self.details_frame = ttk.LabelFrame(result_frame, text="Report details", padding=4)
        self.details_frame.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.details_frame.columnconfigure(0, weight=1)
        self.details_frame.rowconfigure(0, weight=1)

        self.details_text = tk.Text(
            self.details_frame,
            wrap=tk.WORD,
            font=("Consolas", 10),
            padx=8,
            pady=8,
            height=10,
        )
        self.details_text.grid(row=0, column=0, sticky="nsew")
        details_scroll = ttk.Scrollbar(self.details_frame, orient=tk.VERTICAL, command=self.details_text.yview)
        details_scroll.grid(row=0, column=1, sticky="ns")
        self.details_text.configure(yscrollcommand=details_scroll.set)
        self.details_text.tag_configure("warning", foreground="#b00020")
        self.details_text.tag_configure("ok", foreground="#0a6b2b")
        self.details_text.tag_configure("header", font=("Consolas", 10, "bold"))
        self.details_frame.grid_remove()

        # Status bar
        self.status_var = tk.StringVar(value="Ready.")
        status = ttk.Label(outer, textvariable=self.status_var, relief=tk.SUNKEN, anchor="w")
        status.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def _welcome_text(self) -> str:
        return (
            "FPV Drone Conception Tool\n"
            "=========================\n\n"
            "1. Choose mission constraints on the left (size, goal, autonomy, range, payload, VTX).\n"
            "2. Click 'Compute recommendation' to get component specs and performance estimates.\n"
            "3. Click 'Show details' to expand full component specs and rationale.\n"
            "4. Save the report to a .txt file if needed.\n\n"
            "Notes:\n"
            "- Estimates are empirical (momentum theory + calibration constants).\n"
            "- Always validate with bench tests and respect local VTX/VLOS regulations.\n"
            "- See 'Formulas & help' for the full formula documentation.\n"
        )

    @staticmethod
    def _split_report(text: str) -> tuple[str, str]:
        """Split full report into (main_text, details_text).

        Main text keeps everything except the [Details] block.
        Details text contains the [Details] block (including its heading).
        """
        lines = (text or "").splitlines()
        details_start = None
        details_end = None
        for idx, line in enumerate(lines):
            if line.strip() == "[Details]":
                details_start = idx
                continue
            if details_start is not None and line.strip() == "[Warnings / advice]":
                details_end = idx
                break
        if details_start is None:
            return text, ""
        if details_end is None:
            details_end = len(lines)

        main_lines = lines[:details_start] + lines[details_end:]
        details_lines = lines[details_start:details_end]
        # Trim leading/trailing blank lines in details for cleaner display.
        while details_lines and details_lines[-1].strip() == "":
            details_lines.pop()
        while details_lines and details_lines[0].strip() == "":
            details_lines.pop(0)
        # Also collapse duplicate blank line at join point in main.
        cleaned_main: list[str] = []
        for line in main_lines:
            if cleaned_main and cleaned_main[-1] == "" and line == "":
                continue
            cleaned_main.append(line)
        return "\n".join(cleaned_main).strip("\n"), "\n".join(details_lines).strip("\n")

    def _set_report(self, text: str) -> None:
        self._last_report = text
        main_text, details_text = self._split_report(text)

        self.result_text.configure(state=tk.NORMAL)
        self.result_text.delete("1.0", tk.END)
        self.result_text.insert("1.0", main_text)
        self._apply_tags(main_text)
        self.result_text.configure(state=tk.DISABLED)

        if hasattr(self, "details_text"):
            self.details_text.configure(state=tk.NORMAL)
            self.details_text.delete("1.0", tk.END)
            self.details_text.insert("1.0", details_text)
            self._apply_tags_to_widget(self.details_text, details_text)
            self.details_text.configure(state=tk.DISABLED)

    def _apply_tags_to_widget(self, widget: tk.Text, text: str) -> None:
        # Tag WARNING lines and OK verdict lines.
        lines = text.splitlines()
        for i, line in enumerate(lines, start=1):
            line_start = f"{i}.0"
            line_end = f"{i}.end"
            stripped = line.strip()
            upper = line.upper()
            if "WARNING" in upper:
                widget.tag_add("warning", line_start, line_end)
            elif stripped.startswith("Verdict: OK") or stripped.startswith("- OK:"):
                widget.tag_add("ok", line_start, line_end)
            elif stripped.startswith("[") and stripped.endswith("]"):
                widget.tag_add("header", line_start, line_end)
            elif stripped.startswith("FPV DRONE CONCEPTION TOOL") or stripped.startswith("==="):
                widget.tag_add("header", line_start, line_end)

    def _apply_tags(self, text: str) -> None:
        self._apply_tags_to_widget(self.result_text, text)

    def _reset_form(self) -> None:
        # Defaults
        self.size_var.set(SIZE_CATALOG[DroneSize.INCH_5]["label"])
        self.goal_var.set(GOAL_PROFILES[Goal.FREESTYLE]["label"])
        self.autonomy_var.set("5")
        self.range_var.set("1.0")
        self.payload_var.set("0")
        self.vtx_var.set("Auto")
        self.weight_var.set("Over 250 g")

    def _parse_requirements(self) -> MissionRequirements:
        size_label = self.size_var.get().strip()
        goal_label = self.goal_var.get().strip()
        if size_label not in self._size_label_to_enum:
            raise ValueError("Please select a valid drone size.")
        if goal_label not in self._goal_label_to_enum:
            raise ValueError("Please select a valid goal.")

        size = self._size_label_to_enum[size_label]
        goal = self._goal_label_to_enum[goal_label]

        autonomy = _parse_positive_float(self.autonomy_var.get(), "Target autonomy (min)", min_value=0.0, min_exclusive=True)
        if autonomy > 60:
            raise ValueError("Target autonomy (min) must be 60 minutes or less for this tool.")
        range_km = _parse_positive_float(self.range_var.get(), "Target one-way range (km)", min_value=0.0, min_exclusive=False)
        if range_km > 100:
            raise ValueError("Target one-way range (km) must be 100 km or less for this tool.")
        payload = _parse_positive_float(self.payload_var.get(), "Camera / payload (g)", min_value=0.0, min_exclusive=False)
        if payload > 5000:
            raise ValueError("Camera / payload (g) must be 5000 g or less for this tool.")

        vtx_raw = self.vtx_var.get().strip()
        if vtx_raw == "" or vtx_raw == "Auto":
            vtx_power_mw = None
        else:
            try:
                vtx_power_mw = int(vtx_raw)
            except ValueError as exc:
                raise ValueError(f"VTX power must be 'Auto' or an integer mW value (got '{vtx_raw}').") from exc
            if vtx_power_mw not in VTX_POWER_STEPS_MW:
                allowed = ", ".join(str(v) for v in VTX_POWER_STEPS_MW)
                raise ValueError(f"VTX power must be one of ({allowed}) mW, got {vtx_power_mw}.")

        weight_label = self.weight_var.get().strip()
        if weight_label not in self._weight_label_to_enum:
            raise ValueError("Please select a valid weight constraint.")
        weight_constraint = self._weight_label_to_enum[weight_label]

        return MissionRequirements(
            size=size,
            goal=goal,
            autonomy_min=autonomy,
            range_km=range_km,
            payload_g=payload,
            vtx_power_mw=vtx_power_mw,
            weight_constraint=weight_constraint,
            motor_count=4,
        )

    def on_compute(self) -> None:
        try:
            req = self._parse_requirements()
            rec = recommend(req)
            report = rec.format_report()
            self._set_report(report)
            self.status_var.set(f"Recommendation computed: {rec.verdict} — {req.size.value} / {req.goal.value}.")
        except Exception as exc:  # noqa: BLE001 - UI should show friendly error
            messagebox.showerror("Input / calculation error", str(exc))
            self.status_var.set("Error: see message.")

    def on_save_report(self) -> None:
        if not self._last_report.strip():
            messagebox.showerror("Nothing to save", "Compute a recommendation before saving a report.")
            return
        path = filedialog.asksaveasfilename(
            title="Save recommendation report",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialfile="fpv_drone_recommendation.txt",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._last_report)
            self.status_var.set(f"Report saved: {path}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Save error", f"Could not save report:\n{exc}")
            self.status_var.set("Error while saving report.")

    def _formulas_fallback_text(self) -> str:
        return (
            "FPV Drone Conception Tool - Formulas and Justification\n"
            "======================================================\n\n"
            "This window explains the main equations used by the recommendation engine.\n"
            "Values are empirical approximations for comparison and sizing, not bench-test guarantees.\n\n"
            "1) Battery / electrical basics\n"
            "  V_nominal = cells * 3.7 V\n"
            "  V_max     = cells * 4.2 V\n"
            "  E_Wh      = (mAh / 1000) * V_nominal\n"
            "  I_max     = (mAh / 1000) * C_rating\n"
            "  m_batt_g  ~= 0.028 * mAh * cells  (simple LiPo mass model)\n\n"
            "2) RPM and thrust model\n"
            "  RPM_no_load = Kv * V\n"
            "  RPM_loaded  = RPM_no_load * load_factor   (default load_factor = 0.68)\n"
            "  T_theoretical_g = n_motors * 28.35 * pitch_in * diameter_in^3 * RPM_loaded^2 * 1e-10\n"
            "  T_adjusted_g    = T_theoretical_g * efficiency   (default efficiency = 0.80)\n\n"
            "  Why: prop thrust scales strongly with diameter and RPM; pitch/efficiency factors capture\n"
            "  prop loading and real-world losses. Constants are calibrated for typical FPV props.\n\n"
            "3) Weight, thrust-to-weight, hover\n"
            "  AUW_g = base_build_g + battery_g + payload_g\n"
            "  T/W   = max_thrust_g / AUW_g\n"
            "  Hover throttle ratio = AUW_g / max_thrust_g  (clamped/reporting handled in UI logic)\n\n"
            "4) Power and current (momentum-theory based)\n"
            "  Disk area A = n_motors * pi * (D_m/2)^2\n"
            "  P_hover_ideal = ((m*g)^(3/2)) / sqrt(2 * rho * A)\n"
            "  P_hover_elec  = P_hover_ideal / eta_combined   (eta_combined = 0.30)\n"
            "  P_avg_mission = P_hover_elec * mission_power_factor (depends on goal)\n"
            "  P_wot_elec    = ((T_max_N)^(3/2)) / sqrt(2*rho*A) / eta_combined\n"
            "  I = P / V\n\n"
            "5) Flight time and range\n"
            "  Usable energy factor = 0.80 (LiPo reserve / aging margin)\n"
            "  t_min = (mAh/1000 * V_nominal * usable_fraction / P_avg_W) * 60\n"
            "  Range_km = cruise_speed_mps * (t_min*60) * (1 - reserve_fraction) / 1000\n"
            "  reserve_fraction = 0.20\n\n"
            "6) Prop tip speed\n"
            "  v_tip = pi * D_m * RPM / 60\n"
            "  Mach  = v_tip / 343\n"
            "  Warning threshold used: Mach > 0.85 (noise/efficiency/compressibility concerns)\n\n"
            "Worked example (illustrative 5 inch freestyle-style values)\n"
            "  6S -> V_nominal = 22.2 V\n"
            "  1600 Kv * 22.2 V = 35520 RPM no-load; loaded ~ 24154 RPM (x0.68)\n"
            "  With 5x4.3 props and 4 motors, adjusted thrust is computed by the thrust equation above,\n"
            "  then compared to AUW to get T/W and hover throttle.\n"
            "  Flight time is derived from average electrical power and 80% usable battery energy.\n\n"
            "Notes\n"
            "- The tool enforces electrical consistency checks (battery C / ESC current margins).\n"
            "- Real-world results vary with prop brand, motor quality, tune, battery health, wind, temperature.\n"
            "- Always bench-test safely and follow local VTX/VLOS regulations.\n"
        )

    def _load_formulas_text(self) -> tuple[str, str]:
        """Return (text, source_label) for formulas help."""
        doc_path = resource_path("docs", "FORMULAS.md")
        if doc_path.exists():
            try:
                content = doc_path.read_text(encoding="utf-8")
                if content.strip():
                    header = (
                        "Formulas & Justification\n"
                        "Loaded from: docs/FORMULAS.md\n"
                        f"Source path: {doc_path}\n\n"
                    )
                    return header + content, str(doc_path)
            except Exception:
                pass
        return self._formulas_fallback_text(), "built-in summary"

    def on_help(self) -> None:
        text, source = self._load_formulas_text()

        win = tk.Toplevel(self.root)
        win.title("Formulas & Help - FPV Drone Conception Tool")
        win.geometry("900x700")
        win.minsize(700, 450)
        win.transient(self.root)

        container = ttk.Frame(win, padding=10)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(1, weight=1)

        heading = ttk.Label(
            container,
            text="Formulas justification and calculation assumptions",
            font=("TkDefaultFont", 11, "bold"),
        )
        heading.grid(row=0, column=0, sticky="w", pady=(0, 8))

        text_widget = tk.Text(
            container,
            wrap=tk.WORD,
            padx=10,
            pady=10,
            font=("TkDefaultFont", 10),
            spacing1=2,
            spacing3=2,
        )
        text_widget.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(container, orient=tk.VERTICAL, command=text_widget.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        text_widget.configure(yscrollcommand=scroll.set)

        # Styled tags for rendered markdown (no visible markdown syntax).
        text_widget.tag_configure("h1", font=("TkDefaultFont", 15, "bold"), spacing1=4, spacing3=6)
        text_widget.tag_configure("h2", font=("TkDefaultFont", 12, "bold"), spacing1=6, spacing3=4)
        text_widget.tag_configure("h3", font=("TkDefaultFont", 11, "bold"), spacing1=4, spacing3=2)
        text_widget.tag_configure("body", font=("TkDefaultFont", 10))
        text_widget.tag_configure("code", font=("Consolas", 10), background="#f5f5f5", lmargin1=20, lmargin2=20)
        text_widget.tag_configure("bullet", font=("TkDefaultFont", 10), lmargin1=20, lmargin2=36)
        text_widget.tag_configure("table_header", font=("Consolas", 9, "bold"), background="#eef2f7", spacing1=2, spacing3=2)
        text_widget.tag_configure("table_row", font=("Consolas", 9), spacing1=1, spacing3=1)
        text_widget.tag_configure("blank", font=("TkDefaultFont", 4))

        for line, tag in render_markdown(text):
            text_widget.insert(tk.END, line + "\n", (tag,))

        text_widget.configure(state=tk.DISABLED)

        footer = ttk.Frame(container)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, text=f"Source: {source}").grid(row=0, column=0, sticky="w")
        ttk.Button(footer, text="Close", command=win.destroy).grid(row=0, column=1, sticky="e")

        self.status_var.set(f"Opened formulas help window ({source}).")

    def on_about(self) -> None:
        messagebox.showinfo(
            "About",
            "FPV Drone Conception Tool\n\n"
            "A simple Python/Tkinter tool to size FPV drone components from mission constraints.\n"
            "Runtime uses Python standard library only.\n\n"
            "See docs/FORMULAS.md for formulas and assumptions.",
        )

    def _toggle_details(self) -> None:
        self._details_visible = not self._details_visible
        if self._details_visible:
            self.details_frame.grid()
            self.details_toggle.configure(text="Hide details")
        else:
            self.details_frame.grid_remove()
            self.details_toggle.configure(text="Show details")

    def on_reset(self) -> None:
        self._reset_form()
        self._set_report(self._welcome_text())
        self._details_visible = False
        if hasattr(self, "details_frame"):
            self.details_frame.grid_remove()
        if hasattr(self, "details_toggle"):
            self.details_toggle.configure(text="Show details")
        self.status_var.set("Form reset to defaults.")


def main() -> None:
    """Launch the Tkinter UI."""
    root = tk.Tk()
    # Use ttk theme when available
    try:
        style = ttk.Style(root)
        # Prefer a native-looking theme if present
        for theme in ("vista", "clam", "default"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
    except Exception:
        pass
    App(root)
    root.mainloop()
