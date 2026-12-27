# Architecture — FPV Drone Conception Tool

## 1. Goals & constraints (from `AGENTS.md`)

- Ask the user for the basic architecture constraints: drone size, goal, autonomy, range, payload, VTX preference.
- Recommend concrete component characteristics: battery (cells `S`, `mAh`, `C`-rating), propellers (diameter/pitch), motors (`Kv`, stator size), ESC, flight controller, frame, VTX power, camera, receiver.
- User friendly desktop UI.
- Simple Python code, standard library only at runtime (no third-party GUI/physics dependencies).
- All formulas documented in `docs/FORMULAS.md`.
- PyInstaller module producing a single double-clickable `.exe` with no console window.

Entry point contract:
- `python main.py` opens the Tkinter UI directly.
- `python build_exe.py` builds `dist/FPVDroneConceptionTool.exe` (one file, windowed). Double-clicking it opens the same UI.

## 2. File layout

```
main.py                  # Entry point: imports drone_tool.ui and calls main()
build_exe.py             # PyInstaller build module (auto-installs PyInstaller if absent)
requirements.txt         # Build-time dependency: pyinstaller (runtime: stdlib only)
drone_tool/
    __init__.py          # Exposes public API: requirements, recommend, formulas
    models.py            # Dataclasses and enums (MissionRequirements, DroneSize, Goal,
                         # ComponentSpec, Recommendation, Performance)
    catalog.py           # Drone size catalog, component tables, standard value ladders
    formulas.py          # Pure physics/empirical calculation functions (no I/O)
    recommendations.py   # Sizing algorithm: requirements -> Recommendation
    ui.py                # Tkinter GUI (input form, results view, help, save report)
docs/
    ARCHITECTURE.md      # This file
    FORMULAS.md          # Documentation of every formula and calibration constant
tests/                   # pytest suite written by @tester (never edited by @developper)
README.md                # User documentation: run, use, build exe, install
```

All modules must use only the Python standard library (`tkinter`, `dataclasses`, `enum`, `math`, `os`, `sys`, `pathlib`, `subprocess`, `datetime`, `webbrowser`).

## 3. Data model (`drone_tool/models.py`)

- `class DroneSize(str, Enum)` — values: `WHOOP_65`, `MICRO_2`, `INCH_3`, `INCH_3_5`, `INCH_4`, `INCH_5`, `INCH_6`, `INCH_7`, `INCH_10`.
- `class Goal(str, Enum)` — values: `FREESTYLE`, `RACING`, `CINEMATIC`, `LONG_RANGE`, `ALL_ROUND`.
- `class WeightConstraint(str, Enum)` — values: `SUB_250` ("Sub 250 g (regulatory)"), `OVER_250` ("Over 250 g").
- `@dataclass MissionRequirements`:
  - `size: DroneSize`
  - `goal: Goal`
  - `autonomy_min: float` (target flight time in minutes, > 0)
  - `range_km: float` (target one-way range in km, >= 0)
  - `payload_g: float` (camera / extra payload weight in grams, >= 0)
  - `vtx_power_mw: int | None` (`None` = automatic selection)
  - `weight_constraint: WeightConstraint = WeightConstraint.OVER_250`
  - `motor_count: int = 4`
  Validation in `__post_init__` raises `ValueError` with a clear message for out-of-range values (`autonomy_min <= 0`, `range_km < 0`, `payload_g < 0`, `motor_count != 4`, invalid enum, `vtx_power_mw` not in allowed ladder when set, invalid weight constraint).
- `@dataclass ComponentSpec`:
  - `category: str` (e.g. `"Battery"`)
  - `name: str` (short recommended part description)
  - `specs: str` (key numerical characteristics)
  - `rationale: str` (why this choice)
- `@dataclass Performance`:
  - `estimated_weight_g: float`
  - `no_load_rpm: float`
  - `loaded_rpm: float`
  - `max_thrust_g: float`
  - `thrust_to_weight: float`
  - `hover_throttle: float` (0..1, >1 reported as 1 but flagged)
  - `battery_voltage_nominal_v: float`
  - `battery_max_current_a: float`
  - `wot_current_total_a: float`
  - `wot_current_per_motor_a: float`
  - `hover_power_w: float`
  - `average_power_w: float`
  - `estimated_flight_time_min: float`
  - `estimated_range_km: float`
  - `prop_tip_speed_mps: float`
  - `prop_tip_speed_mach: float`
- `@dataclass Recommendation`:
  - `requirements: MissionRequirements`
  - `components: list[ComponentSpec]`
  - `performance: Performance`
  - `warnings: list[str]`
  - `verdict: str` (`"OK"` or `"REVIEW"`)
  - `summary: str` (human-readable 2-3 sentence summary)
  - `def format_report(self) -> str` (full plain-text report for save-to-file and API compatibility; section order: `[Recommended components]`, `[Performance estimate]`, `[Details]`, `[Warnings / advice]`, `[Notes]`). The report must be user-friendly:
    - Start with a clear verdict block: `DOABLE: YES` when verdict is `OK`, else `DOABLE: NO` followed by a short "Why:" list of reasons (one per warning).
    - Then a compact 2-column component table with rows in this order: `Motors`, `FC`, `ESC`, `Battery`, `Prop`, `Frame`, `VTX`, `RX`, `Camera`. The spec column should be concise and practical (e.g. `1404 4500Kv`, `3525 3-blade`, `6S 1000mAh 100C`). Keep internal `components` list/categories unchanged for API/tests.
    - Then a short performance summary (label weight clearly as `Drone weight (estimated) : <g>`; include weight limit status, T/W, hover throttle, flight time, range, current margins).
    - Do NOT include a `[Mission requirements]` echo section in the report.
    - End with a brief empirical-estimate note.
  - `def format_main_report(self) -> str`: `format_report()` minus the `[Details]` block (verdict, quick table, performance, warnings, notes). Displayed by default in the UI.
  - `def format_details(self) -> str`: the `[Details]` block only (full component names/specs/rationales plus extra performance metrics). Displayed in the UI on demand via an accordion.

## 4. Catalog (`drone_tool/catalog.py`)

`SIZE_CATALOG: dict[DroneSize, dict]` with fields:
`label`, `frame_diagonal_mm`, `prop_diameter_in`, `prop_pitch_in`, `motor_stator`, `motor_kv`, `battery_cells`, `battery_mah`, `battery_c_rating`, `base_weight_g` (frame + motors + ESC + FC + VTX + camera + receiver + props, **without** battery and user payload), `fc_size`, `esc_base_a`, `cruise_speed_mps`.

| Size | label | diagonal mm | prop (in) | motor | Kv | cells | base mAh | base C | base weight g | FC mm | cruise m/s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| WHOOP_65 | Tiny Whoop 65 mm | 65 | 1.7x1.5 | 0802 | 19500 | 1 | 450 | 60 | 40 | 20x20 | 6 |
| MICRO_2 | Micro 2" (85 mm) | 85 | 2.0x1.7 | 1103 | 11000 | 2 | 450 | 80 | 62 | 20x20 | 8 |
| INCH_3 | 3 inch (130 mm) | 130 | 3.0x3.0 | 1404 | 4500 | 4 | 850 | 100 | 140 | 20x20 | 11 |
| INCH_3_5 | 3.5 inch (150 mm) | 150 | 3.5x3.0 | 1506 | 3800 | 4 | 1000 | 100 | 170 | 25.5x25.5 | 12 |
| INCH_4 | 4 inch (165 mm) | 165 | 4.0x4.0 | 2004 | 3200 | 4 | 1300 | 100 | 220 | 25.5x25.5 | 13 |
| INCH_5 | 5 inch (220 mm) | 220 | 5.0x4.3 | 2207 | 1600 | 6 | 1300 | 100 | 320 | 30.5x30.5 | 15 |
| INCH_6 | 6 inch (280 mm) | 280 | 6.0x5.0 | 2407 | 1150 | 6 | 2200 | 100 | 420 | 30.5x30.5 | 15 |
| INCH_7 | 7 inch (320 mm) | 320 | 7.0x4.7 | 2806.5 | 900 | 6 | 4000 | 100 | 520 | 30.5x30.5 | 15 |
| INCH_10 | 10 inch (450 mm) | 450 | 10.0x4.5 | 3115 | 700 | 6 | 6000 | 60 | 950 | 30.5x30.5 | 16 |

`GOAL_PROFILES: dict[Goal, dict]` with fields:
`label`, `target_tw` (minimum acceptable thrust-to-weight), `pitch_delta_in`, `kv_factor`, `mission_power_factor`, `speed_factor`, `blades`, `description`.

| Goal | label | target T/W | pitch delta | Kv factor | power factor | speed factor | blades |
|---|---|---|---|---|---|---|---|
| FREESTYLE | Freestyle / acro | 4.0 | +0.0 | 1.00 | 1.70 | 1.00 | 3 |
| RACING | Racing | 6.0 | -0.6 | 1.08 | 2.20 | 1.45 | 3 |
| CINEMATIC | Cinematic / smooth | 2.5 | -0.2 | 0.95 | 1.30 | 0.80 | 3 |
| LONG_RANGE | Long range / cruise | 2.5 | -0.4 | 0.92 | 1.15 | 1.00 | 2 |
| ALL_ROUND | All-round / beginner | 3.0 | -0.1 | 0.95 | 1.40 | 0.85 | 3 |

Standard ladders:
- `BATTERY_MAH_STEPS = (450, 650, 850, 1000, 1300, 1500, 1800, 2200, 2600, 3000, 4000, 5000, 6000, 8000, 10000)`
- `BATTERY_C_STEPS = (60, 80, 100, 120, 150, 180)`
- `ESC_A_STEPS = (6, 10, 15, 20, 25, 35, 45, 60, 80, 100, 120)`
- `VTX_POWER_STEPS_MW = (0, 100, 200, 400, 600, 800, 1000, 1600)` (0 = no VTX, only when user explicitly selects)

## 5. Formulas (`drone_tool/formulas.py`)

Every function is pure (no I/O, no global mutable state), type-annotated, and documented with the matching section name of `docs/FORMULAS.md`. Exact signatures:

```python
CELL_NOMINAL_V = 3.7
CELL_MAX_V = 4.2
GRAMS_PER_OUNCE = 28.35
THRUST_COEFF = 1e-10
THRUST_EFFICIENCY = 0.8
LOADED_RPM_FACTOR = 0.68
AIR_DENSITY_KG_M3 = 1.225
GRAVITY_M_S2 = 9.80665
HOVER_COMBINED_EFFICIENCY = 0.30
USABLE_BATTERY_FRACTION = 0.80
RANGE_RESERVE_FRACTION = 0.20
SPEED_OF_SOUND_M_S = 343.0
INCH_TO_METER = 0.0254
BATTERY_G_PER_MAH_CELL = 0.028

def nominal_voltage(cells: int) -> float
def max_charge_voltage(cells: int) -> float
def no_load_rpm(kv: float, voltage: float) -> float
def loaded_rpm(kv: float, voltage: float, load_factor: float = LOADED_RPM_FACTOR) -> float
def max_battery_current(capacity_mah: float, c_rating: float) -> float
def battery_energy_wh(capacity_mah: float, voltage: float) -> float
def battery_weight_g(capacity_mah: float, cells: int) -> float
def theoretical_thrust_grams(prop_diameter_in: float, prop_pitch_in: float,
                             rpm: float, motor_count: int = 4) -> float
def adjusted_thrust_grams(prop_diameter_in: float, prop_pitch_in: float,
                          rpm: float, motor_count: int = 4,
                          efficiency: float = THRUST_EFFICIENCY) -> float
def thrust_to_weight_ratio(thrust_g: float, weight_g: float) -> float
def hover_throttle_ratio(weight_g: float, max_thrust_g: float) -> float
def prop_disk_area_m2(prop_diameter_in: float, motor_count: int = 4) -> float
def ideal_hover_power_w(weight_g: float, prop_diameter_in: float, motor_count: int = 4) -> float
def hover_electrical_power_w(weight_g: float, prop_diameter_in: float,
                             motor_count: int = 4,
                             combined_efficiency: float = HOVER_COMBINED_EFFICIENCY) -> float
def wot_electrical_power_w(max_thrust_g: float, prop_diameter_in: float,
                           motor_count: int = 4,
                           combined_efficiency: float = HOVER_COMBINED_EFFICIENCY) -> float
def current_from_power(power_w: float, voltage: float) -> float
def flight_time_min(capacity_mah: float, voltage: float, power_w: float,
                    usable_fraction: float = USABLE_BATTERY_FRACTION) -> float
def range_km(speed_mps: float, flight_time_minutes: float,
             reserve_fraction: float = RANGE_RESERVE_FRACTION) -> float
def prop_tip_speed_mps(prop_diameter_in: float, rpm: float) -> float
def tip_speed_mach(tip_speed_mps: float) -> float
```

All functions must guard against non-positive inputs where physically required by raising `ValueError`. `hover_throttle_ratio` returns `weight_g / max_thrust_g` (may be > 1 to signal inability to hover; UI/recommendations interpret it).

## 6. Sizing algorithm (`drone_tool/recommendations.py`)

Public API:
```python
def recommend(requirements: MissionRequirements) -> Recommendation
def nearest_step(value: float, steps: tuple) -> float
def auto_vtx_power_mw(range_km: float, goal: Goal) -> int
```

Steps:
1. Validate `requirements` (dataclass `__post_init__`), load `SIZE_CATALOG[req.size]` and `GOAL_PROFILES[req.goal]`.
2. Choose prop geometry: `diameter = catalog.prop_diameter_in`, `pitch = max(1.0, catalog.prop_pitch_in + profile.pitch_delta_in)`, motor `kv = round(catalog.motor_kv * profile.kv_factor / 50) * 50`. Propellers are recommended using the standard 4-digit FPV size code plus blade count, e.g. `3525 3-blade` or `3626 2-blade`: `format_prop_code(diameter_in, pitch_in)` builds `diameter_code` as `round(diameter * 10)` padded to 2 digits for `diameter < 10` (else `round(diameter)`), and `pitch_code` as `round(pitch * 10)` padded to 2 digits (`3.5x2.5 -> 3525`, `3.6x2.6 -> 3626`, `5.0x4.3 -> 5043`, `10.0x4.5 -> 1045`).
3. Battery cells = catalog `battery_cells`; nominal voltage = `nominal_voltage(cells)`.
4. Iterative capacity sizing (4 iterations) starting from catalog `battery_mah`:
   - `total_weight = catalog.base_weight_g + battery_weight_g(capacity_mah, cells) + req.payload_g`
   - `average_power = hover_electrical_power_w(total_weight, diameter, motor_count) * profile.mission_power_factor`
   - `achieved_time = flight_time_min(capacity_mah, voltage, average_power)`
   - `capacity_mah = nearest_step(capacity_mah * clamp(req.autonomy_min / achieved_time, 0.5, 2.0), BATTERY_MAH_STEPS)` (clamp final capacity to `[450, 10000]`).
5. Recompute final weight, `n_rpm`, `l_rpm`, max thrust using `adjusted_thrust_grams(diameter, pitch, loaded_rpm(kv, voltage), motor_count)`, T/W, hover throttle, hover power, average power, flight time.
6. Compute WOT power from max thrust with `wot_electrical_power_w`, total and per-motor current at nominal voltage (`current_from_power`). Choose `c_rating = nearest_step(max(catalog.battery_c_rating, 1.25 * wot_current_total_a / (capacity_mah/1000)), BATTERY_C_STEPS)` and `esc_a = nearest_step(max(catalog.esc_base_a, 1.25 * wot_current_per_motor_a, 1.1 * (max_battery_current(capacity_mah, c_rating) / motor_count)), ESC_A_STEPS)`.
7. Choose cruise speed = `catalog.cruise_speed_mps * profile.speed_factor`; estimated range = `range_km(speed, achieved_time)`. Choose `vtx_power_mw = req.vtx_power_mw if req.vtx_power_mw is not None else auto_vtx_power_mw(req.range_km, req.goal)`.
8. Build `components` list of `ComponentSpec` in this order: Frame, Propellers, Motors, ESC, Flight controller, Battery, VTX, Camera, Radio receiver. Include all numerical characteristics and a short rationale for each. `Propellers.name` uses `"<prop_code> <blades>-blade propeller"` (e.g. `"3530 3-blade propeller"`); `Propellers.specs` keeps `Diameter ... in, pitch ... in, <blades>-blade` and includes the `Code <prop_code>`. `summary` mentions the prop code and blade count.
9. Build `warnings` list (human-readable, French-friendly English; no false alarm when a constraint is satisfied):
   - `T/W < profile.target_tw` → advise smaller prop / higher Kv / lighter build / more cells.
   - `hover_throttle > 0.8` → too heavy to fly safely.
   - `prop_tip_speed_mach > 0.85` → advise smaller prop or lower Kv.
   - `max_battery_current < wot_current_total_a` → battery C-rating insufficient.
   - `esc_a < wot_current_per_motor_a` → ESC rating insufficient.
   - `achieved_time < 0.85 * req.autonomy_min` → target autonomy not reached; advise larger battery or lower payload.
   - `req.range_km > estimated_range_km` → target range not reached at this autonomy/speed; advise more capacity, lower cruise speed or higher-efficiency setup.
   - `payload_g > 0.4 * (base_weight_g + battery_weight)` → heavy payload warning.
10. `verdict = "REVIEW" if warnings else "OK"`; build `summary` mentioning the size class, goal, cells/mAh, prop, Kv, T/W, flight time and range.
11. `format_report()` returns a clean multi-section text report: header/verdict, component quick table (fixed widths, prop row shows `<prop_code> <blades>-blade`), performance metrics, details block, warnings/advice, and a note that estimates are empirical. `format_main_report()` omits `[Details]`; `format_details()` returns just the `[Details]` block.

`auto_vtx_power_mw(range_km, goal)`:
- `100` if `< 0.5 km`, `200` if `< 1.5`, `400` if `< 3`, `600` if `< 5`, `800` if `< 8`, `1000` if `< 12`, else `1600`; for `RACING` cap at `200`, for `FREESTYLE` cap at `600`, for `CINEMATIC` cap at `800`. Always return a value from `VTX_POWER_STEPS_MW`.

`nearest_step(value, steps)`: returns the closest value from the sorted `steps` tuple (ties round up).

## 7. GUI (`drone_tool/ui.py`)

Tkinter / `ttk` application, title `"FPV Drone Conception Tool"`, initial size ~`1000x720`, resizable, minimum size `820x600`.

- Left/top input frame `"Mission constraints"` with labeled widgets and unit hints:
  - `Drone size` (`ttk.Combobox`, read-only, values from `SIZE_CATALOG` labels)
  - `Goal` (`ttk.Combobox`, read-only, values from `GOAL_PROFILES` labels)
  - `Target autonomy (min)` (`ttk.Spinbox` or `ttk.Entry`, default `5`, range `0.5..60`)
  - `Target one-way range (km)` (default `1.0`, range `0..100`)
  - `Camera / payload (g)` (default `0`, range `0..5000`)
  - `VTX power (mW)` (`ttk.Combobox`, `"Auto"` + steps 100..1600, default `"Auto"`)
  - `Weight constraint` (`ttk.Combobox`, read-only, `"Sub 250 g (regulatory)"` / `"Over 250 g"`, default `"Over 250 g"`)
- Buttons: `"Compute recommendation"` (primary), `"Save report..."`, `"Formulas & help"`, `"Reset"`.
- Right/bottom results area showing `Recommendation.format_main_report()` in a read-only `tk.Text` with color tags for warnings (`WARNING` in red, `OK` in green) and section headers. Below it, an **accordion** button (`"Show details"` / `"Hide details"`) expands/collapses a read-only details text widget containing `Recommendation.format_details()` (full component specs/rationales and extra metrics). The details are hidden by default so the main report stays short; `"Save report..."` still writes the complete `format_report()` in UTF-8.
- Menu bar: `File` (Compute, Save report, Exit), `Help` (Formulas documentation, About).
- On invalid input: `messagebox.showerror` with the exact validation message; never crash.
- `"Formulas & help"` opens a dedicated in-app window (Toplevel) with a scrollable, styled `tk.Text` widget that renders `docs/FORMULAS.md` (loaded via `resource_path`, `sys._MEIPASS` when frozen, else project root) into **clean formatted content — no visible Markdown syntax**. Pure helper `render_markdown(text: str) -> list[tuple[str, str]]` converts Markdown headings (`#`/`##`/`###`), `**bold**`, `` `code` ``, fenced code blocks, bullet lists (`- `) and pipe tables into `(line, tag)` pairs with tags `h1`, `h2`, `h3`, `body`, `code`, `bullet`, `table_header`, `table_row`. Inline markers (`**`, backticks, `*`, `[text](url)`) are stripped; table separator rows and pipe characters are removed; tables are aligned with spaces. A usable built-in plain-text formula summary is shown when the doc file is missing. No external browser is required.
- `"Save report..."` uses `filedialog.asksaveasfilename(defaultextension=".txt")` and writes `format_report()` in UTF-8.
- `def main() -> None` creates the root window and starts `mainloop()`; `if __name__ == "__main__": main()` in `main.py`.
- No network access, no external files required to run (except optional docs for the help button).

## 8. Build & packaging (`build_exe.py`, `requirements.txt`)

- `requirements.txt`: `pyinstaller>=5.0` (comment: only needed to build the exe; running `main.py` needs no pip install).
- `build_exe.py`: pure stdlib script:
  - Checks `importlib.util.find_spec("PyInstaller")`; if missing, runs `[sys.executable, "-m", "pip", "install", "-r", "requirements.txt"]`.
  - Runs `[sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--name", "FPVDroneConceptionTool", "--add-data", f"docs{os.pathsep}docs", "main.py"]` where `os.pathsep` is `";"` on Windows and `":"` on POSIX.
  - Uses `subprocess.run(..., check=True)` and prints the resulting exe path `dist/FPVDroneConceptionTool.exe`.
  - Safe when launched from any current working directory: resolves paths relative to `Path(__file__).resolve().parent`.
- `README.md` documents: running `python main.py`, using the UI, building with `python build_exe.py`, installing (copy `dist/FPVDroneConceptionTool.exe` anywhere, optionally create a desktop shortcut), and double-clicking to run. Also explains that the formulas are in `docs/FORMULAS.md`.

## 9. Acceptance criteria

1. `python main.py` launches the Tkinter UI without errors and computes a full recommendation for every size × goal combination (9 × 5 = 45 combinations) without exceptions.
2. All values in `Performance` are finite, positive (except `hover_throttle` which is in a sensible range), and physically coherent: increasing `Kv` increases thrust; increasing `mAh` increases flight time; increasing payload decreases T/W and flight time; increasing `diameter` increases prop disk area and decreases ideal hover power.
3. For the built-in catalog defaults (no payload, goal matching each class), T/W is within realistic ranges: whoop ~2-4, 3"-4" ~4-8, 5" ~4-7, 7"-10" ~2-4, and estimated flight times are within 2-30 minutes.
4. `recommend()` enforces electrical consistency: chosen battery max current >= WOT total current and chosen ESC rating >= WOT per-motor current for all 45 combinations.
5. `main.py` and all `drone_tool/*` modules import only the Python standard library.
6. `python build_exe.py` invokes PyInstaller with `--onefile --windowed` and produces `dist/FPVDroneConceptionTool.exe`; the built exe runs the UI on double-click (verified with `--version`-free smoke launch where possible).
7. Every formula implemented in `formulas.py` is documented by name and equation in `docs/FORMULAS.md`.
8. The formulas/help window displays formulas with no visible Markdown syntax (`#`, `**`, backticks, raw table pipes, code fences) and includes headings, equations, constants, tables and worked example.
9. Propeller recommendations use the 4-digit size code plus blade count (e.g. `3525 3-blade`), in both component specs and the quick report table.
10. UI shows the verdict/quick table/performance/warnings by default and puts the `[Details]` block behind an accordion toggle (hidden initially); saving the report preserves the full text.
