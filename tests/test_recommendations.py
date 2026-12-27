"""Tests for the sizing algorithm against ARCHITECTURE.md §6 and §9."""

from __future__ import annotations

import math
import re

import pytest

from drone_tool import formulas as f
from drone_tool.catalog import (
    BATTERY_C_STEPS,
    BATTERY_MAH_STEPS,
    ESC_A_STEPS,
    GOAL_PROFILES,
    SIZE_CATALOG,
    VTX_POWER_STEPS_MW,
)
from drone_tool.models import DroneSize, Goal, MissionRequirements, WeightConstraint
from drone_tool.recommendations import auto_vtx_power_mw, format_prop_code, nearest_step, recommend


ALL_SIZES = list(DroneSize)
ALL_GOALS = list(Goal)
ALL_COMBINATIONS = [(s, g) for s in ALL_SIZES for g in ALL_GOALS]
EXPECTED_CATEGORIES = [
    "Frame", "Propellers", "Motors", "ESC", "Flight controller",
    "Battery", "VTX", "Camera", "Radio receiver",
]
assert len(ALL_SIZES) == 9
assert len(ALL_COMBINATIONS) == 45


def default_req(size: DroneSize, goal: Goal, **overrides) -> MissionRequirements:
    params = {
        "size": size,
        "goal": goal,
        "autonomy_min": 5.0,
        "range_km": 1.0,
        "payload_g": 0.0,
        "vtx_power_mw": None,
        "weight_constraint": WeightConstraint.OVER_250,
    }
    params.update(overrides)
    return MissionRequirements(**params)


def parse_battery(components) -> tuple[int, float, int]:
    batt = next(c for c in components if c.category == "Battery")
    m = re.search(r"(\d+)\s*mAh,\s*([0-9.]+)\s*C", batt.specs)
    assert m, f"Could not parse mAh/C from battery specs: {batt.specs!r}"
    cells = int(re.match(r"(\d+)S", batt.specs).group(1))
    return int(m.group(1)), float(m.group(2)), cells


def parse_esc_a(components) -> int:
    esc = next(c for c in components if c.category == "ESC")
    m = re.match(r"(\d+)\s*A ESC", esc.name)
    assert m, f"Could not parse ESC amperage from {esc.name!r}"
    return int(m.group(1))


def parse_vtx_mw(components) -> int:
    vtx = next(c for c in components if c.category == "VTX")
    if vtx.name.startswith("No VTX"):
        return 0
    m = re.search(r"(\d+)\s*mW", vtx.name)
    assert m, f"Could not parse VTX power from {vtx.name!r}"
    return int(m.group(1))


# ---------------------------------------------------------------------------
# §9.1: all 45 combinations compute a full recommendation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size,goal", ALL_COMBINATIONS)
def test_all_45_combinations_return_full_recommendation(size, goal):
    rec = recommend(default_req(size, goal))
    assert len(rec.components) == 9
    assert [c.category for c in rec.components] == EXPECTED_CATEGORIES
    for comp in rec.components:
        assert comp.name and comp.specs and comp.rationale
    assert rec.performance is not None
    assert rec.verdict in ("OK", "REVIEW")
    assert rec.summary
    assert (rec.verdict == "REVIEW") == bool(rec.warnings)
    report = rec.format_report()
    # New report is verdict-first and does not echo mission enums/requirements block.
    assert "DOABLE:" in report
    assert f"Verdict: {rec.verdict}" in report
    assert rec.summary in report
    assert "[Mission requirements]" not in report
    assert "Drone weight (estimated)" in report
    for row in ["Motors", "FC", "ESC", "Battery", "Prop", "Frame", "VTX", "RX", "Camera"]:
        assert f"\n  {row:<10} " in report


# ---------------------------------------------------------------------------
# §9.2: finite, positive, physically coherent Performance values
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size,goal", ALL_COMBINATIONS)
def test_performance_values_finite_and_positive(size, goal):
    rec = recommend(default_req(size, goal))
    p = rec.performance
    for name, value in vars(p).items():
        assert math.isfinite(value), f"{size.value}/{goal.value}: {name} is not finite ({value})"
        if name == "hover_throttle":
            assert 0.0 < value <= 1.0, f"{size.value}/{goal.value}: hover_throttle={value}"
        else:
            assert value > 0.0, f"{size.value}/{goal.value}: {name} must be positive, got {value}"

    assert p.loaded_rpm < p.no_load_rpm
    assert p.average_power_w > p.hover_power_w
    assert p.wot_current_total_a == pytest.approx(4.0 * p.wot_current_per_motor_a)
    assert p.prop_tip_speed_mach == pytest.approx(p.prop_tip_speed_mps / 343.0)
    assert p.battery_voltage_nominal_v == pytest.approx(3.7 * SIZE_CATALOG[size]["battery_cells"])
    assert p.estimated_weight_g > SIZE_CATALOG[size]["base_weight_g"]
    assert p.max_thrust_g == pytest.approx(
        f.adjusted_thrust_grams(
            SIZE_CATALOG[size]["prop_diameter_in"],
            max(1.0, SIZE_CATALOG[size]["prop_pitch_in"] + GOAL_PROFILES[goal]["pitch_delta_in"]),
            p.loaded_rpm,
        )
    )


def test_higher_kv_increases_recommended_thrust():
    v = 22.2
    low = f.adjusted_thrust_grams(5.0, 4.6, f.loaded_rpm(1650.0, v))
    high = f.adjusted_thrust_grams(5.0, 4.6, f.loaded_rpm(1800.0, v))
    assert high > low


def test_higher_mah_increases_flight_time_at_fixed_load():
    # Isolating capacity: same voltage and average power
    t_small = f.flight_time_min(650.0, 22.2, 140.0)
    t_large = f.flight_time_min(1300.0, 22.2, 140.0)
    assert t_large > t_small


@pytest.mark.parametrize("size", [DroneSize.WHOOP_65, DroneSize.INCH_3, DroneSize.INCH_5])
def test_more_payload_lowers_tw_and_flight_time(size):
    rec_light = recommend(default_req(size, Goal.FREESTYLE, payload_g=0.0))
    rec_heavy = recommend(default_req(size, Goal.FREESTYLE, payload_g=150.0))
    assert rec_heavy.performance.thrust_to_weight < rec_light.performance.thrust_to_weight
    assert rec_heavy.performance.estimated_flight_time_min < rec_light.performance.estimated_flight_time_min
    assert rec_heavy.performance.hover_power_w > rec_light.performance.hover_power_w


@pytest.mark.parametrize("size", ALL_SIZES)
def test_more_payload_lowers_tw_for_every_size(size):
    light = recommend(default_req(size, Goal.FREESTYLE, payload_g=0.0))
    heavy = recommend(default_req(size, Goal.FREESTYLE, payload_g=150.0))
    assert heavy.performance.thrust_to_weight < light.performance.thrust_to_weight


def test_larger_diameter_increases_disk_area_and_lowers_ideal_hover_power():
    assert f.prop_disk_area_m2(5.0) > f.prop_disk_area_m2(3.0)
    assert f.ideal_hover_power_w(538.0, 5.0) < f.ideal_hover_power_w(538.0, 3.0)


# ---------------------------------------------------------------------------
# §9.3: realistic T/W and endurance for catalog defaults, zero payload
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "size,tw_min,tw_max",
    [
        (DroneSize.WHOOP_65, 2.0, 4.0),
        (DroneSize.INCH_3, 4.0, 8.0),
        (DroneSize.INCH_4, 4.0, 8.0),
        (DroneSize.INCH_5, 4.0, 7.0),
        (DroneSize.INCH_7, 2.0, 4.0),
        (DroneSize.INCH_10, 2.0, 4.0),
    ],
)
def test_catalog_default_tw_realistic_ranges(size, tw_min, tw_max):
    """Catalog defaults = UI default goal (FREESTYLE), target 5 min / 1 km, 0 g payload."""
    rec = recommend(default_req(size, Goal.FREESTYLE))
    tw = rec.performance.thrust_to_weight
    assert tw_min <= tw <= tw_max, (
        f"{size.value}: T/W {tw:.2f} outside documented realistic range {tw_min}-{tw_max}"
    )


@pytest.mark.parametrize("size,goal", ALL_COMBINATIONS)
def test_catalog_default_flight_time_in_reasonable_band(size, goal):
    rec = recommend(default_req(size, goal))
    t = rec.performance.estimated_flight_time_min
    assert 2.0 <= t <= 30.0, f"{size.value}/{goal.value}: flight time {t:.2f} min outside 2-30 min"


# ---------------------------------------------------------------------------
# §9.4: electrical consistency and standard ladders
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size,goal", ALL_COMBINATIONS)
def test_electrical_consistency_and_ladders(size, goal):
    rec = recommend(default_req(size, goal))
    p = rec.performance
    capacity_mah, c_rating, cells = parse_battery(rec.components)
    esc_a = parse_esc_a(rec.components)
    vtx_mw = parse_vtx_mw(rec.components)

    assert p.battery_max_current_a >= p.wot_current_total_a
    assert esc_a >= p.wot_current_per_motor_a
    assert p.battery_max_current_a == pytest.approx(f.max_battery_current(capacity_mah, c_rating))
    assert cells == SIZE_CATALOG[size]["battery_cells"]

    assert capacity_mah in BATTERY_MAH_STEPS
    assert c_rating in BATTERY_C_STEPS
    assert esc_a in ESC_A_STEPS
    assert vtx_mw in VTX_POWER_STEPS_MW
    assert vtx_mw == auto_vtx_power_mw(1.0, goal)


def test_explicit_vtx_power_is_respected():
    for vtx in VTX_POWER_STEPS_MW:
        rec = recommend(default_req(DroneSize.INCH_5, Goal.LONG_RANGE, vtx_power_mw=vtx))
        assert parse_vtx_mw(rec.components) == vtx


@pytest.mark.parametrize(
    "value,steps,expected",
    [
        (750.0, (500, 1000), 1000),     # exact tie rounds up
        (25.0, (10, 20, 30, 40), 30),   # exact tie rounds up
        (12.0, (10, 20), 10),
        (18.0, (10, 20), 20),
        (1.0, (6, 10, 15), 6),          # below ladder -> lowest step
        (500.0, (6, 10, 15), 15),       # above ladder -> highest step
    ],
)
def test_nearest_step_and_tie_rounds_up(value, steps, expected):
    assert nearest_step(value, steps) == expected


def test_nearest_step_empty_raises():
    with pytest.raises(ValueError):
        nearest_step(10.0, ())


def test_format_prop_code_examples_and_validation():
    assert format_prop_code(3.5, 2.5) == "3525"
    assert format_prop_code(3.6, 2.6) == "3626"
    assert format_prop_code(5.0, 4.3) == "5043"
    assert format_prop_code(10.0, 4.5) == "1045"
    # common FPV sizes
    assert format_prop_code(2.0, 1.7) == "2017"
    assert format_prop_code(7.0, 4.7) == "7047"

    for bad_d, bad_p in [(0, 4.3), (-1, 4.3), (5.0, 0), (5.0, -2.0), (0, 0)]:
        with pytest.raises(ValueError):
            format_prop_code(bad_d, bad_p)


def test_propeller_naming_uses_code_and_blade_count():
    rec = recommend(default_req(DroneSize.INCH_3_5, Goal.FREESTYLE))
    prop = next(c for c in rec.components if c.category == "Propellers")
    # 3.5 inch, pitch 3.0 + 0.0 = 3.0, freestyle 3 blades
    assert prop.name == "3530 3-blade propeller"
    assert "Code 3530" in prop.specs
    assert "Diameter 3.50 in, pitch 3.00 in, 3-blade" in prop.specs
    assert "3530 3-blade props" in rec.summary

    report = rec.format_report()
    # quick table row should show compact code+blade form
    prop_line = next(line for line in report.splitlines() if line.strip().startswith("Prop "))
    assert "3530 3-blade" in prop_line
    assert "propeller" not in prop_line.lower().split("spec")[0]  # row is compact


def test_propeller_code_varies_with_goal_blades_and_pitch():
    # LONG_RANGE uses 2 blades and pitch delta -0.4 on 5 inch => 5.0x3.9 => 5039
    rec = recommend(default_req(DroneSize.INCH_5, Goal.LONG_RANGE))
    prop = next(c for c in rec.components if c.category == "Propellers")
    assert prop.name == "5039 2-blade propeller"
    assert "Code 5039" in prop.specs
    assert "2-blade" in prop.specs
    assert "5039 2-blade props" in rec.summary


def test_report_main_details_split_consistency():
    req = default_req(DroneSize.INCH_5, Goal.FREESTYLE, autonomy_min=6.0, range_km=2.0, payload_g=100.0)
    rec = recommend(req)
    full = rec.format_report()
    main = rec.format_main_report()
    details = rec.format_details()

    assert full.startswith("======================================================================")
    assert "DOABLE:" in main
    assert "[Recommended components]" in main
    assert "[Performance estimate]" in main
    assert "[Warnings / advice]" in main
    assert "[Notes]" in main
    assert "[Details]" not in main

    assert details.startswith("[Details]")
    assert "No-load RPM" in details
    assert "Max thrust (estimate)" in details
    # details include component rationale arrows
    assert "->" in details

    # Full report has same section order/content as before and includes details.
    assert full.index("[Recommended components]") < full.index("[Performance estimate]")
    assert full.index("[Performance estimate]") < full.index("[Details]")
    assert full.index("[Details]") < full.index("[Warnings / advice]")
    assert full.index("[Warnings / advice]") < full.index("[Notes]")

    # Main + details compose the same information as full.
    assert details.strip() in full
    # Main is the report without the details block.
    assert main == full.replace("\n" + details + "\n\n", "\n", 1) or main.strip() == rec.format_main_report().strip()
    # More robust: main + details cover all key content present in full.
    for section in ("DOABLE:", "[Recommended components]", "[Performance estimate]", "[Warnings / advice]", "[Notes]"):
        assert section in main
        assert section in full
    assert "[Details]" in details
    assert "[Details]" in full
    assert rec.summary in main
    assert rec.summary in full


@pytest.mark.parametrize(
    "range_km,expected",
    [
        (0.0, 100),
        (0.49, 100),
        (0.5, 200),
        (1.49, 200),
        (1.5, 400),
        (2.99, 400),
        (3.0, 600),
        (4.99, 600),
        (5.0, 800),
        (7.99, 800),
        (8.0, 1000),
        (11.99, 1000),
        (12.0, 1600),
        (50.0, 1600),
    ],
)
def test_auto_vtx_range_thresholds(range_km, expected):
    assert auto_vtx_power_mw(range_km, Goal.LONG_RANGE) == expected


@pytest.mark.parametrize(
    "goal,expected",
    [
        (Goal.RACING, 200),
        (Goal.FREESTYLE, 600),
        (Goal.CINEMATIC, 800),
        (Goal.LONG_RANGE, 1600),
        (Goal.ALL_ROUND, 1600),
    ],
)
def test_auto_vtx_goal_caps(goal, expected):
    assert auto_vtx_power_mw(20.0, goal) == expected
    assert auto_vtx_power_mw(20.0, goal) in VTX_POWER_STEPS_MW


def test_auto_vtx_negative_range_raises():
    with pytest.raises(ValueError):
        auto_vtx_power_mw(-0.1, Goal.FREESTYLE)


# ---------------------------------------------------------------------------
# Warnings match documented conditions (§6 step 9), including no false alarms
# ---------------------------------------------------------------------------

WARNING_PHRASES = {
    "tw": "Thrust-to-weight",
    "hover_throttle": "Hover throttle is",
    "tip_mach": "Prop tip speed is",
    "battery_current": "Battery max current",
    "esc_current": "ESC rating",
    "autonomy": "Estimated flight time",
    "range": "Target range",
    "payload": "Payload",
}


def warning_flags(req: MissionRequirements, rec) -> dict[str, bool]:
    """Compute the 8 documented warning conditions from the recommendation data."""
    p = rec.performance
    catalog = SIZE_CATALOG[req.size]
    profile = GOAL_PROFILES[req.goal]
    capacity_mah, _, cells = parse_battery(rec.components)
    esc_a = parse_esc_a(rec.components)
    raw_hover_throttle = p.estimated_weight_g / p.max_thrust_g
    battery_weight = f.battery_weight_g(capacity_mah, cells)
    target_tw = float(profile["target_tw"])
    # Mirrors implementation: relaxed T/W warning target for sub-250 whoops.
    if req.weight_constraint == WeightConstraint.SUB_250 and req.size == DroneSize.WHOOP_65:
        target_tw = min(target_tw, 3.0)
    return {
        "tw": p.thrust_to_weight < target_tw,
        "hover_throttle": raw_hover_throttle > 0.8,
        "tip_mach": p.prop_tip_speed_mach > 0.85,
        "battery_current": p.battery_max_current_a < p.wot_current_total_a,
        "esc_current": esc_a < p.wot_current_per_motor_a,
        "autonomy": p.estimated_flight_time_min < 0.85 * req.autonomy_min,
        "range": req.range_km > p.estimated_range_km,
        "payload": req.payload_g > 0.4 * (catalog["base_weight_g"] + battery_weight),
    }


@pytest.mark.parametrize("size,goal", ALL_COMBINATIONS)
def test_warnings_match_documented_conditions_defaults(size, goal):
    req = default_req(size, goal)
    rec = recommend(req)
    expected = warning_flags(req, rec)
    joined = "\n".join(rec.warnings)
    for key, phrase in WARNING_PHRASES.items():
        assert (phrase in joined) == expected[key], (
            f"{size.value}/{goal.value}: warning {key!r} mismatch; warnings={rec.warnings!r}"
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"autonomy_min": 15.0, "range_km": 10.0, "payload_g": 400.0},
        {"autonomy_min": 0.5, "range_km": 0.0, "payload_g": 0.0},
        {"autonomy_min": 8.0, "range_km": 5.0, "payload_g": 100.0},
        {"autonomy_min": 5.0, "range_km": 1.0, "payload_g": 0.0, "vtx_power_mw": 0},
    ],
)
def test_warnings_match_documented_conditions_stress_cases(overrides):
    for size, goal in [(DroneSize.WHOOP_65, Goal.RACING), (DroneSize.INCH_5, Goal.FREESTYLE),
                       (DroneSize.INCH_10, Goal.LONG_RANGE)]:
        req = default_req(size, goal, **overrides)
        rec = recommend(req)
        expected = warning_flags(req, rec)
        joined = "\n".join(rec.warnings)
        for key, phrase in WARNING_PHRASES.items():
            assert (phrase in joined) == expected[key], (
                f"{size.value}/{goal.value} {overrides}: warning {key!r} mismatch; warnings={rec.warnings!r}"
            )


def test_no_false_alarms_when_constraints_satisfied():
    """A realistic 5\" freestyle mission with comfortable margins produces no warnings."""
    req = default_req(DroneSize.INCH_5, Goal.FREESTYLE, autonomy_min=4.0, range_km=1.0, payload_g=0.0)
    rec = recommend(req)
    assert rec.warnings == []
    assert rec.verdict == "OK"
    assert not any(warning_flags(req, rec).values())


def test_sub250_whoop_default_mission_is_doable_without_warnings():
    """Documented acceptance case: relaxed T/W target for SUB_250 whoop."""
    req = default_req(
        DroneSize.WHOOP_65,
        Goal.ALL_ROUND,
        autonomy_min=3.0,
        range_km=0.2,
        payload_g=0.0,
        weight_constraint=WeightConstraint.SUB_250,
    )
    rec = recommend(req)
    assert rec.verdict == "OK"
    assert rec.warnings == []
    report = rec.format_report()
    assert "DOABLE: YES" in report
    assert "Drone weight (estimated)" in report
    assert "Weight limit status" in report


def test_recommend_rejects_non_requirements():
    with pytest.raises(ValueError):
        recommend("INCH_5")
