"""Tests for data models, validation and report formatting."""

from __future__ import annotations

import pytest

from drone_tool.catalog import (
    BATTERY_C_STEPS,
    BATTERY_MAH_STEPS,
    ESC_A_STEPS,
    GOAL_PROFILES,
    SIZE_CATALOG,
    VTX_POWER_STEPS_MW,
)
from drone_tool.models import (
    ComponentSpec,
    DroneSize,
    Goal,
    MissionRequirements,
    Performance,
    Recommendation,
)
from drone_tool.recommendations import recommend


EXPECTED_SIZES = [
    "WHOOP_65", "MICRO_2", "INCH_3", "INCH_4",
    "INCH_5", "INCH_6", "INCH_7", "INCH_10",
]
EXPECTED_GOALS = ["FREESTYLE", "RACING", "CINEMATIC", "LONG_RANGE", "ALL_ROUND"]


def test_enum_values():
    assert [s.value for s in DroneSize] == EXPECTED_SIZES
    assert [g.value for g in Goal] == EXPECTED_GOALS


def test_catalogs_and_ladders_match_documented_tables():
    assert set(SIZE_CATALOG) == set(DroneSize)
    assert set(GOAL_PROFILES) == set(Goal)
    assert BATTERY_MAH_STEPS == (
        450, 650, 850, 1000, 1300, 1500, 1800, 2200, 2600, 3000, 4000, 5000, 6000, 8000, 10000
    )
    assert BATTERY_C_STEPS == (60, 80, 100, 120, 150, 180)
    assert ESC_A_STEPS == (6, 10, 15, 20, 25, 35, 45, 60, 80, 100, 120)
    assert VTX_POWER_STEPS_MW == (0, 100, 200, 400, 600, 800, 1000, 1600)

    # Spot-check documented catalog values (ARCHITECTURE.md §4)
    assert SIZE_CATALOG[DroneSize.WHOOP_65]["motor_kv"] == 19500
    assert SIZE_CATALOG[DroneSize.INCH_5]["prop_diameter_in"] == 5.0
    assert SIZE_CATALOG[DroneSize.INCH_5]["battery_cells"] == 6
    assert SIZE_CATALOG[DroneSize.INCH_5]["base_weight_g"] == 320
    assert SIZE_CATALOG[DroneSize.INCH_10]["battery_mah"] == 6000
    assert GOAL_PROFILES[Goal.RACING]["target_tw"] == 6.0
    assert GOAL_PROFILES[Goal.LONG_RANGE]["blades"] == 2


def test_valid_mission_requirements():
    req = MissionRequirements(DroneSize.INCH_5, Goal.FREESTYLE, 5.0, 1.0, 0.0, None)
    assert req.motor_count == 4
    assert req.vtx_power_mw is None
    for vtx in VTX_POWER_STEPS_MW:
        r = MissionRequirements(DroneSize.WHOOP_65, Goal.CINEMATIC, 0.5, 0.0, 0.0, vtx)
        assert r.vtx_power_mw == vtx


@pytest.mark.parametrize(
    "kwargs",
    [
        {"size": "INCH_5"},
        {"size": None},
        {"goal": "FREESTYLE"},
        {"goal": None},
        {"autonomy_min": 0},
        {"autonomy_min": -5},
        {"autonomy_min": "5"},
        {"range_km": -0.1},
        {"range_km": "1"},
        {"payload_g": -1},
        {"payload_g": None},
        {"motor_count": 3},
        {"motor_count": 6},
        {"motor_count": "4"},
        {"vtx_power_mw": 300},
        {"vtx_power_mw": -100},
        {"vtx_power_mw": "400"},
        {"vtx_power_mw": 200.5},
    ],
)
def test_mission_requirements_validation_errors(kwargs):
    base = {
        "size": DroneSize.INCH_5,
        "goal": Goal.FREESTYLE,
        "autonomy_min": 5.0,
        "range_km": 1.0,
        "payload_g": 0.0,
        "vtx_power_mw": None,
    }
    base.update(kwargs)
    with pytest.raises(ValueError):
        MissionRequirements(**base)


def test_recommendation_format_report_sections_and_categories():
    req = MissionRequirements(DroneSize.INCH_5, Goal.FREESTYLE, 5.0, 1.0, 0.0, None)
    rec = recommend(req)
    report = rec.format_report()
    assert isinstance(report, str)
    for section in (
        "FPV DRONE CONCEPTION TOOL - RECOMMENDATION REPORT",
        "Verdict:",
        "Summary:",
        "[Mission requirements]",
        "[Recommended components]",
        "[Performance estimate]",
        "[Warnings / advice]",
        "[Notes]",
    ):
        assert section in report

    categories = [
        "Frame", "Propellers", "Motors", "ESC", "Flight controller",
        "Battery", "VTX", "Camera", "Radio receiver",
    ]
    for category in categories:
        assert category in report

    assert req.size.value in report
    assert req.goal.value in report
    assert "Estimated AUW" in report
    assert "Estimated flight time" in report
    assert "prop/motor brand" in report or "empirical" in report
    # Every component contributes its name, specs and rationale to the report
    for comp in rec.components:
        assert isinstance(comp, ComponentSpec)
        assert comp.name in report
        assert comp.specs in report
        if comp.rationale:
            assert comp.rationale in report


def test_format_report_with_empty_components_and_no_performance():
    req = MissionRequirements(DroneSize.WHOOP_65, Goal.ALL_ROUND, 3.0, 0.0, 0.0, None)
    rec = Recommendation(requirements=req)
    report = rec.format_report()
    assert "[Recommended components]" in report
    assert "[Warnings / advice]" in report
    assert "- OK:" in report
    assert "[Performance estimate]" not in report


def test_performance_dataclass_fields():
    names = set(Performance.__dataclass_fields__)
    expected = {
        "estimated_weight_g", "no_load_rpm", "loaded_rpm", "max_thrust_g",
        "thrust_to_weight", "hover_throttle", "battery_voltage_nominal_v",
        "battery_max_current_a", "wot_current_total_a", "wot_current_per_motor_a",
        "hover_power_w", "average_power_w", "estimated_flight_time_min",
        "estimated_range_km", "prop_tip_speed_mps", "prop_tip_speed_mach",
    }
    assert names == expected
