"""Tkinter GUI for the FPV drone conception tool."""

from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from .catalog import GOAL_PROFILES, SIZE_CATALOG, VTX_POWER_STEPS_MW
from .models import DroneSize, Goal, MissionRequirements
from .recommendations import recommend


APP_TITLE = "FPV Drone Conception Tool"
APP_MIN_W = 820
APP_MIN_H = 600
APP_INIT_W = 1000
APP_INIT_H = 720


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
                "from range/goal. All estimates are empirical."
            ),
            justify=tk.LEFT,
        )
        hint.grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=(12, 0))

        # Right: results
        result_frame = ttk.LabelFrame(outer, text="Recommendation / report", padding=6)
        result_frame.grid(row=1, column=1, sticky="nsew")
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)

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
            "3. Save the report to a .txt file if needed.\n\n"
            "Notes:\n"
            "- Estimates are empirical (momentum theory + calibration constants).\n"
            "- Always validate with bench tests and respect local VTX/VLOS regulations.\n"
            "- See 'Formulas & help' for the full formula documentation.\n"
        )

    def _set_report(self, text: str) -> None:
        self._last_report = text
        self.result_text.configure(state=tk.NORMAL)
        self.result_text.delete("1.0", tk.END)
        self.result_text.insert("1.0", text)
        self._apply_tags(text)
        self.result_text.configure(state=tk.DISABLED)

    def _apply_tags(self, text: str) -> None:
        # Tag WARNING lines and OK verdict lines.
        lines = text.splitlines()
        for i, line in enumerate(lines, start=1):
            line_start = f"{i}.0"
            line_end = f"{i}.end"
            stripped = line.strip()
            upper = line.upper()
            if "WARNING" in upper:
                self.result_text.tag_add("warning", line_start, line_end)
            elif stripped.startswith("Verdict: OK") or stripped.startswith("- OK:"):
                self.result_text.tag_add("ok", line_start, line_end)
            elif stripped.startswith("[") and stripped.endswith("]"):
                self.result_text.tag_add("header", line_start, line_end)
            elif stripped.startswith("FPV DRONE CONCEPTION TOOL") or stripped.startswith("==="):
                self.result_text.tag_add("header", line_start, line_end)

    def _reset_form(self) -> None:
        # Defaults
        self.size_var.set(SIZE_CATALOG[DroneSize.INCH_5]["label"])
        self.goal_var.set(GOAL_PROFILES[Goal.FREESTYLE]["label"])
        self.autonomy_var.set("5")
        self.range_var.set("1.0")
        self.payload_var.set("0")
        self.vtx_var.set("Auto")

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

        return MissionRequirements(
            size=size,
            goal=goal,
            autonomy_min=autonomy,
            range_km=range_km,
            payload_g=payload,
            vtx_power_mw=vtx_power_mw,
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

    def on_help(self) -> None:
        doc_path = resource_path("docs", "FORMULAS.md")
        if doc_path.exists():
            try:
                # webbrowser.open expects a URL; on Windows a path works too, but use as_uri for robustness
                webbrowser.open(doc_path.as_uri())
                self.status_var.set(f"Opened formulas documentation: {doc_path}")
                return
            except Exception:
                # Fall back to in-app dialog
                pass
        # Fallback: show short in-app help
        fallback = (
            "Formulas documentation could not be opened as a file.\n\n"
            "Key points:\n"
            "- Thrust uses the empirical relation from main.py: T = n * 28.35 * P * D^3 * RPM^2 * 1e-10 (g), "
            "adjusted by 0.8 and loaded RPM factor 0.68.\n"
            "- Hover/flight time uses momentum-theory power with combined efficiency 0.30 and 80% usable battery.\n"
            "- Range uses cruise speed * usable flight time with 20% reserve.\n\n"
            "See docs/FORMULAS.md in the project for full equations and constants."
        )
        messagebox.showinfo("Formulas & help", fallback)
        self.status_var.set("Shown in-app formulas help (docs/FORMULAS.md not found).")

    def on_about(self) -> None:
        messagebox.showinfo(
            "About",
            "FPV Drone Conception Tool\n\n"
            "A simple Python/Tkinter tool to size FPV drone components from mission constraints.\n"
            "Runtime uses Python standard library only.\n\n"
            "See docs/FORMULAS.md for formulas and assumptions.",
        )

    def on_reset(self) -> None:
        self._reset_form()
        self._set_report(self._welcome_text())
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
