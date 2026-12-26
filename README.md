# FPV Drone Conception Tool

A simple Python desktop tool that helps FPV drone pilots size a build from mission constraints.

It asks for basic architecture constraints (drone size, goal, autonomy, range, payload, VTX preference) and recommends concrete component characteristics:
- battery type/capacity (cells `S`, `mAh`, `C` rating)
- propeller size (diameter/pitch/blade count)
- motor size and Kv
- ESC rating
- flight controller mounting size
- frame class
- VTX power
- camera/receiver guidance

The tool also shows performance estimates (weight, thrust-to-weight, hover throttle, current/power, flight time, range, prop tip speed) and warnings when a constraint is not satisfied.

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

1. Select a **Drone size** (Tiny Whoop to 10").
2. Select a **Goal** (Freestyle, Racing, Cinematic, Long range, All-round).
3. Enter mission constraints:
   - **Target autonomy (min)**
   - **Target one-way range (km)**
   - **Camera / payload (g)**
   - **VTX power (mW)** (`Auto` lets the tool pick based on range/goal)
4. Click **Compute recommendation**.
5. Review the component list, performance estimates, and warnings.
6. Optionally click **Save report...** to export the report as a `.txt` file.
7. Click **Formulas & help** to open `docs/FORMULAS.md` (or an in-app fallback message).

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
