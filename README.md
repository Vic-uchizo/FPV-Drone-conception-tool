# FPV Drone Conception Tool

A simple Python desktop tool that helps FPV drone pilots size a build from mission constraints.

It asks for basic architecture constraints (drone size, goal, autonomy, range, payload, VTX preference, weight constraint) and recommends concrete component characteristics:
- battery type/capacity (cells `S`, `mAh`, `C` rating)
- propeller size (diameter/pitch/blade count)
- motor size and Kv
- ESC rating
- flight controller mounting size
- frame class
- VTX power
- camera/receiver guidance

The tool also shows performance estimates (weight, thrust-to-weight, hover throttle, current/power, flight time, range, prop tip speed) and warnings when a constraint is not satisfied. Propeller recommendations are shown as a practical 4-digit FPV code plus blade count (for example `3530 3-blade`).

## Requirements

- Python 3.10+ (standard library only for running the app)
- Tkinter (included with most standard Python installs on Windows)

No third-party packages are required to run `main.py`.

## Run from source

From the project root:

```bash
python main.py
```

This opens the Tkinter UI directly.

## How to use

1. Select a **Drone size** (Tiny Whoop to 10", including 3.5").
2. Select a **Goal** (Freestyle, Racing, Cinematic, Long range, All-round).
3. Enter mission constraints:
   - **Target autonomy (min)**
   - **Target one-way range (km)**
   - **Camera / payload (g)**
   - **VTX power (mW)** (`Auto` lets the tool pick based on range/goal)
   - **Weight constraint** (`Sub 250 g (regulatory)` or `Over 250 g`)
4. Click **Compute recommendation**.
5. Review the report: it starts with a clear `DOABLE: YES/NO` verdict (and why if not), then a compact component spec table (including prop code + blade count like `3530 3-blade`), then key performance/limit checks (including drone weight).
6. Click **Show details** to expand the accordion with full component specs/rationale and extra performance metrics (hidden by default to keep the report readable).
7. Optionally click **Save report...** to export the full report (main report + details) as a `.txt` file.
8. Click **Formulas & help** to open an in-app formulas window that renders `docs/FORMULAS.md` as clean formatted content (headings, tables, bullets, code/equations) with no visible Markdown syntax. A built-in plain-text fallback is used if the doc is missing.

## Build a double-clickable `.exe` (Windows)

Build-time dependency: PyInstaller (see `requirements.txt`).

From the project root:

```bash
python build_exe.py
```

What this does:
- checks for PyInstaller
- installs it from `requirements.txt` if missing
- runs PyInstaller with `--onefile --windowed`
- bundles `docs/` into the executable
- outputs:

```text
dist/FPVDroneConceptionTool.exe
```

## Install / run the built executable

1. Build the exe with `python build_exe.py`.
2. Copy `dist/FPVDroneConceptionTool.exe` anywhere you want (e.g. Desktop or a tools folder).
3. Double-click `FPVDroneConceptionTool.exe` to run.
4. (Optional) Create a desktop shortcut to the exe.

No console window is shown (windowed build).

## Formulas and assumptions

All formulas and calibration constants used by the tool are documented in:

- `docs/FORMULAS.md`

The estimates are empirical/momentum-theory approximations for comparison and sizing guidance. Always validate with real component datasheets, bench tests, and safe flight practices. Respect local VTX power and VLOS regulations.

## Project structure

- `main.py` - app entry point
- `drone_tool/` - application package (models, catalog, formulas, recommendations, UI)
- `docs/FORMULAS.md` - formula documentation
- `docs/ARCHITECTURE.md` - implementation architecture
- `build_exe.py` - PyInstaller build script
- `tests/` - tests (maintained separately)
