"""Cross-check documented catalog and worked example against implementation.

Sources: docs/ARCHITECTURE.md §4 and docs/FORMULAS.md §6.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from drone_tool.catalog import (
    BATTERY_C_STEPS,
    BATTERY_MAH_STEPS,
    ESC_A_STEPS,
    GOAL_PROFILES,
    SIZE_CATALOG,
    VTX_POWER_STEPS_MW,
)
from drone_tool.models import DroneSize, Goal, MissionRequirements
from drone_tool.recommendations import recommend

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _section(text: str, number: int) -> str:
    """Return the text of a '## <number>. ...' section up to the next '## '."""
    match = re.search(rf"^## {number}\. .*$", text, flags=re.MULTILINE)
    assert match is not None, f"Section {number} not found"
    start = match.end()
    next_section = re.search(r"^## ", text[start:], flags=re.MULTILINE)
    return text[start : start + next_section.start()] if next_section else text[start:]


def test_architecture_section4_catalog_table_matches_code():
    """Every row of the §4 catalog table must match SIZE_CATALOG exactly."""
    doc = (PROJECT_ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    section = _section(doc, 4)
    section = section.split("GOAL_PROFILES", 1)[0]  # only the SIZE_CATALOG table
    table_lines = [line for line in section.splitlines() if line.startswith("|")]
    assert len(table_lines) >= 2 + len(DroneSize)

    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    assert headers == [
        "Size",
        "label",
        "diagonal mm",
        "prop (in)",
        "motor",
        "Kv",
        "cells",
        "base mAh",
        "base C",
        "base weight g",
        "FC mm",
        "cruise m/s",
    ]

    field_map = {
        "label": "label",
        "diagonal mm": "frame_diagonal_mm",
        "motor": "motor_stator",
        "Kv": "motor_kv",
        "cells": "battery_cells",
        "base mAh": "battery_mah",
        "base C": "battery_c_rating",
        "base weight g": "base_weight_g",
        "FC mm": "fc_size",
        "cruise m/s": "cruise_speed_mps",
    }

    seen = set()
    for line in table_lines[2:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        row = dict(zip(headers, cells))
        size = DroneSize[row["Size"]]
        seen.add(size)
        entry = SIZE_CATALOG[size]
        for column, key in field_map.items():
            expected = entry[key]
            actual = row[column]
            if isinstance(expected, str):
                assert actual.strip("'\"") == expected, f"{size.value}.{key}"
            else:
                assert float(actual) == pytest.approx(float(expected)), f"{size.value}.{key}"
        diameter, pitch = row["prop (in)"].split("x")
        assert float(diameter) == pytest.approx(entry["prop_diameter_in"]), f"{size.value}.prop_diameter_in"
        assert float(pitch) == pytest.approx(entry["prop_pitch_in"]), f"{size.value}.prop_pitch_in"
    assert seen == set(DroneSize)


def test_architecture_section4_goal_profiles_and_ladders_match_code():
    """Goal profile table and standard ladders in §4 match catalog.py."""
    doc = (PROJECT_ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    section = _section(doc, 4)
    goal_part = section.split("GOAL_PROFILES", 1)[1]
    table_lines = [line for line in goal_part.splitlines() if line.startswith("|")]
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    assert headers == [
        "Goal", "label", "target T/W", "pitch delta", "Kv factor",
        "power factor", "speed factor", "blades",
    ]
    field_map = {
        "label": "label",
        "target T/W": "target_tw",
        "pitch delta": "pitch_delta_in",
        "Kv factor": "kv_factor",
        "power factor": "mission_power_factor",
        "speed factor": "speed_factor",
        "blades": "blades",
    }
    seen = set()
    for line in table_lines[2:]:
        row = dict(zip(headers, [c.strip() for c in line.strip("|").split("|")]))
        goal = Goal[row["Goal"]]
        seen.add(goal)
        entry = GOAL_PROFILES[goal]
        for column, key in field_map.items():
            expected = entry[key]
            actual = row[column].lstrip("+")
            if isinstance(expected, str):
                assert actual.strip("'\"") == expected, f"{goal.value}.{key}"
            else:
                assert float(actual) == pytest.approx(float(expected)), f"{goal.value}.{key}"
    assert seen == set(Goal)

    assert "BATTERY_MAH_STEPS = " + str(BATTERY_MAH_STEPS) in section
    assert "BATTERY_C_STEPS = " + str(BATTERY_C_STEPS) in section
    assert "ESC_A_STEPS = " + str(ESC_A_STEPS) in section
    assert "VTX_POWER_STEPS_MW = " + str(VTX_POWER_STEPS_MW) in section


def test_formulas_section6_worked_example_matches_recommend():
    """The 5\" freestyle worked example in FORMULAS.md §6 matches recommend()."""
    doc = (PROJECT_ROOT / "docs" / "FORMULAS.md").read_text(encoding="utf-8")
    section = _section(doc, 6)
    assert "INCH_5" in section and "FREESTYLE" in section

    rec = recommend(
        MissionRequirements(
            size=DroneSize.INCH_5,
            goal=Goal.FREESTYLE,
            autonomy_min=5.0,
            range_km=1.0,
            payload_g=0.0,
            vtx_power_mw=None,
        )
    )
    p = rec.performance
    bat = next(c for c in rec.components if c.category == "Battery")
    esc = next(c for c in rec.components if c.category == "ESC")

    # §6 base values
    assert "D = 5.0 in" in section
    assert "P = 4.3 in" in section
    assert "Kv = 1600" in section
    assert "m_base = 320 g" in section
    assert "Q₀ = 1300 mAh" in section
    assert "U_nom = 22.2 V" in section
    assert "cruise = 15 m/s" in section
    assert rec.requirements.size == DroneSize.INCH_5
    assert p.battery_voltage_nominal_v == pytest.approx(22.2)
    assert "6S" in bat.name and "650 mAh" in bat.name and "120" in bat.name

    # §6 step 1 (1300 mAh starting point)
    assert p.prop_tip_speed_mps == pytest.approx(161.0, abs=1.0)
    assert p.prop_tip_speed_mach == pytest.approx(0.47, abs=0.02)

    # §6 step 2 & 3 (final capacity / mass / power / time / RPM)
    assert p.estimated_weight_g == pytest.approx(429.0, abs=0.5)
    assert p.hover_power_w == pytest.approx(81.7, rel=0.02)
    assert p.average_power_w == pytest.approx(138.9, rel=0.02)
    assert p.estimated_flight_time_min == pytest.approx(5.0, abs=0.2)
    assert p.no_load_rpm == pytest.approx(35520.0, abs=1.0)
    assert p.loaded_rpm == pytest.approx(24154.0, abs=1.0)

    # §6 step 4 (thrust, T/W, hover throttle, tip speed)
    assert p.max_thrust_g == pytest.approx(2845.0, rel=0.02)
    assert p.thrust_to_weight == pytest.approx(6.6, abs=0.2)
    assert p.hover_throttle == pytest.approx(0.15, abs=0.02)

    # §6 step 5 (WOT power/current, battery & ESC selection, range)
    p_wot = 1394.0
    assert p.wot_current_total_a == pytest.approx(62.8, abs=0.5)
    assert p.wot_current_per_motor_a == pytest.approx(15.7, abs=0.2)
    assert p.battery_max_current_a == pytest.approx(78.0, abs=0.5)
    assert p.battery_max_current_a >= p.wot_current_total_a
    assert "35 A" in esc.name
    assert p.estimated_range_km == pytest.approx(3.6, abs=0.1)
    assert p_wot / p.battery_voltage_nominal_v == pytest.approx(p.wot_current_total_a, rel=0.02)
