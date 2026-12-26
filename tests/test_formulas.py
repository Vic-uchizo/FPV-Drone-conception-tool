"""Tests for drone_tool.formulas against the equations in docs/FORMULAS.md."""

from __future__ import annotations

import math

import pytest

from drone_tool import formulas as f


# ---------------------------------------------------------------------------
# Documented constants (FORMULAS.md §1, ARCHITECTURE.md §5)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "name,expected",
    [
        ("CELL_NOMINAL_V", 3.7),
        ("CELL_MAX_V", 4.2),
        ("GRAMS_PER_OUNCE", 28.35),
        ("THRUST_COEFF", 1e-10),
        ("THRUST_EFFICIENCY", 0.8),
        ("LOADED_RPM_FACTOR", 0.68),
        ("AIR_DENSITY_KG_M3", 1.225),
        ("GRAVITY_M_S2", 9.80665),
        ("HOVER_COMBINED_EFFICIENCY", 0.30),
        ("USABLE_BATTERY_FRACTION", 0.80),
        ("RANGE_RESERVE_FRACTION", 0.20),
        ("SPEED_OF_SOUND_M_S", 343.0),
        ("INCH_TO_METER", 0.0254),
        ("BATTERY_G_PER_MAH_CELL", 0.028),
    ],
)
def test_documented_constants(name, expected):
    assert getattr(f, name) == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Exact equation checks (FORMULAS.md §2-4)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cells", [1, 2, 4, 6])
def test_nominal_and_max_charge_voltage(cells):
    assert f.nominal_voltage(cells) == pytest.approx(3.7 * cells)
    assert f.max_charge_voltage(cells) == pytest.approx(4.2 * cells)
    assert f.max_charge_voltage(cells) > f.nominal_voltage(cells)


def test_no_load_and_loaded_rpm():
    kv, voltage = 1650.0, 22.2
    no_load = kv * voltage
    assert f.no_load_rpm(kv, voltage) == pytest.approx(no_load)
    assert f.loaded_rpm(kv, voltage) == pytest.approx(0.68 * kv * voltage)
    assert f.loaded_rpm(kv, voltage) == pytest.approx(0.68 * no_load)
    assert f.loaded_rpm(kv, voltage, load_factor=0.5) == pytest.approx(0.5 * kv * voltage)
    assert 0 < f.loaded_rpm(kv, voltage) < f.no_load_rpm(kv, voltage)


def test_max_battery_current():
    assert f.max_battery_current(1300.0, 100.0) == pytest.approx((1300.0 / 1000.0) * 100.0)
    assert f.max_battery_current(650.0, 150.0) == pytest.approx(97.5)


def test_battery_energy_wh():
    assert f.battery_energy_wh(1300.0, 22.2) == pytest.approx((1300.0 / 1000.0) * 22.2)


@pytest.mark.parametrize("capacity_mah,cells,expected", [
    (450, 1, 12.6),
    (1300, 4, 145.6),
    (1300, 6, 218.4),
    (4000, 6, 672.0),
])
def test_battery_weight_g(capacity_mah, cells, expected):
    assert f.battery_weight_g(capacity_mah, cells) == pytest.approx(0.028 * capacity_mah * cells)
    assert f.battery_weight_g(capacity_mah, cells) == pytest.approx(expected)


def test_theoretical_and_adjusted_thrust_grams():
    d, pitch, rpm, n = 5.0, 4.6, 24908.0, 4
    theo = n * 28.35 * pitch * (d ** 3) * (rpm ** 2) * 1e-10
    assert f.theoretical_thrust_grams(d, pitch, rpm, n) == pytest.approx(theo)
    assert f.adjusted_thrust_grams(d, pitch, rpm, n) == pytest.approx(0.8 * theo)
    assert f.adjusted_thrust_grams(d, pitch, rpm, n, efficiency=0.5) == pytest.approx(0.5 * theo)
    assert f.adjusted_thrust_grams(d, pitch, rpm, n) < f.theoretical_thrust_grams(d, pitch, rpm, n)
    # Two motors produce half the thrust of four
    assert f.theoretical_thrust_grams(d, pitch, rpm, 2) == pytest.approx(theo / 2.0)


def test_thrust_to_weight_and_hover_throttle():
    assert f.thrust_to_weight_ratio(3236.0, 538.0) == pytest.approx(3236.0 / 538.0)
    assert f.hover_throttle_ratio(538.0, 3236.0) == pytest.approx(538.0 / 3236.0)
    # > 1 signals inability to hover (documented in ARCHITECTURE.md §5)
    assert f.hover_throttle_ratio(4000.0, 3236.0) == pytest.approx(4000.0 / 3236.0)
    assert f.hover_throttle_ratio(4000.0, 3236.0) > 1.0


def test_prop_disk_area_m2():
    d, n = 5.0, 4
    area = n * math.pi * ((d * 0.0254 / 2.0) ** 2)
    assert f.prop_disk_area_m2(d, n) == pytest.approx(area)
    assert f.prop_disk_area_m2(5.0) == pytest.approx(0.05067075, rel=1e-4)
    assert f.prop_disk_area_m2(5.0, 2) == pytest.approx(area / 2.0)


def test_ideal_and_electrical_hover_power():
    weight_g, d, n = 538.0, 5.0, 4
    weight_n = (weight_g / 1000.0) * 9.80665
    area = n * math.pi * ((d * 0.0254 / 2.0) ** 2)
    ideal = (weight_n ** 1.5) / math.sqrt(2.0 * 1.225 * area)
    assert f.ideal_hover_power_w(weight_g, d, n) == pytest.approx(ideal)
    assert f.hover_electrical_power_w(weight_g, d, n) == pytest.approx(ideal / 0.30)
    assert f.hover_electrical_power_w(weight_g, d, n, combined_efficiency=0.5) == pytest.approx(ideal / 0.5)
    assert f.hover_electrical_power_w(weight_g, d, n) > f.ideal_hover_power_w(weight_g, d, n)


def test_wot_electrical_power():
    thrust_g, d, n = 3236.0, 5.0, 4
    thrust_n = (thrust_g / 1000.0) * 9.80665
    area = n * math.pi * ((d * 0.0254 / 2.0) ** 2)
    expected = ((thrust_n ** 1.5) / math.sqrt(2.0 * 1.225 * area)) / 0.30
    assert f.wot_electrical_power_w(thrust_g, d, n) == pytest.approx(expected)
    assert f.wot_electrical_power_w(thrust_g, d, n, combined_efficiency=0.5) == pytest.approx(expected * 0.30 / 0.5)
    # WOT power exceeds hover power because max thrust exceeds weight
    assert f.wot_electrical_power_w(thrust_g, d, n) > f.hover_electrical_power_w(538.0, d, n)


def test_current_from_power():
    assert f.current_from_power(1692.0, 22.2) == pytest.approx(1692.0 / 22.2)
    assert f.current_from_power(0.0, 22.2) == 0.0


def test_flight_time_min():
    q, u, p = 1300.0, 22.2, 195.0
    expected = 60.0 * 0.80 * ((q / 1000.0) * u) / p
    assert f.flight_time_min(q, u, p) == pytest.approx(expected)
    assert f.flight_time_min(q, u, p, usable_fraction=0.5) == pytest.approx(
        60.0 * 0.5 * ((q / 1000.0) * u) / p
    )


def test_range_km():
    assert f.range_km(15.0, 5.0) == pytest.approx(15.0 * (5.0 * 60.0) * (1.0 - 0.20) / 1000.0)
    assert f.range_km(15.0, 5.0, reserve_fraction=0.0) == pytest.approx(4.5)
    assert f.range_km(15.0, 5.0, reserve_fraction=0.5) == pytest.approx(2.25)


def test_prop_tip_speed_and_mach():
    d, rpm = 5.0, 24908.0
    v_tip = math.pi * (d * 0.0254) * rpm / 60.0
    assert f.prop_tip_speed_mps(d, rpm) == pytest.approx(v_tip)
    assert f.tip_speed_mach(v_tip) == pytest.approx(v_tip / 343.0)
    assert f.tip_speed_mach(0.0) == 0.0


def test_worked_example_5_inch_freestyle():
    """Cross-check the numbers from FORMULAS.md §6 (5" freestyle, no payload)."""
    assert f.nominal_voltage(6) == pytest.approx(22.2)
    m = 320.0 + f.battery_weight_g(650.0, 6)
    assert m == pytest.approx(429.4, abs=0.5)
    hover_power = f.hover_electrical_power_w(m, 5.0)
    avg_power = hover_power * 1.70
    assert avg_power == pytest.approx(139.0, rel=0.05)

    rpm_loaded = f.loaded_rpm(1650.0, 22.2)
    assert f.no_load_rpm(1650.0, 22.2) == pytest.approx(36630.0)
    assert rpm_loaded == pytest.approx(24908.4, abs=1.0)

    thrust = f.adjusted_thrust_grams(5.0, 4.6, rpm_loaded)
    assert thrust == pytest.approx(3236.0, rel=0.02)
    assert f.thrust_to_weight_ratio(thrust, m) == pytest.approx(7.5, abs=0.6)
    assert f.prop_tip_speed_mps(5.0, rpm_loaded) == pytest.approx(166.0, abs=1.0)
    wot_power = f.wot_electrical_power_w(thrust, 5.0)
    assert f.current_from_power(wot_power, 22.2) == pytest.approx(76.0, rel=0.05)
    assert f.max_battery_current(650.0, 150.0) == pytest.approx(97.5)
    assert f.tip_speed_mach(f.prop_tip_speed_mps(5.0, rpm_loaded)) == pytest.approx(0.48, abs=0.02)


# ---------------------------------------------------------------------------
# Physical coherence / monotonicity (ARCHITECTURE.md §9.2)
# ---------------------------------------------------------------------------

def test_higher_kv_increases_thrust():
    rpm_low = f.loaded_rpm(1650.0, 22.2)
    rpm_high = f.loaded_rpm(1950.0, 22.2)
    assert f.adjusted_thrust_grams(5.0, 4.6, rpm_high) > f.adjusted_thrust_grams(5.0, 4.6, rpm_low)
    assert f.theoretical_thrust_grams(5.0, 4.6, rpm_high) > f.theoretical_thrust_grams(5.0, 4.6, rpm_low)


def test_higher_mah_increases_flight_time():
    low = f.flight_time_min(650.0, 22.2, 140.0)
    high = f.flight_time_min(1300.0, 22.2, 140.0)
    assert high > low
    assert high == pytest.approx(2.0 * low)


def test_larger_diameter_increases_area_and_decreases_ideal_hover_power():
    area_small = f.prop_disk_area_m2(3.0)
    area_large = f.prop_disk_area_m2(5.0)
    assert area_large > area_small
    assert f.ideal_hover_power_w(538.0, 5.0) < f.ideal_hover_power_w(538.0, 3.0)
    assert f.hover_electrical_power_w(538.0, 5.0) < f.hover_electrical_power_w(538.0, 3.0)


def test_more_weight_increases_hover_power_and_decreases_tw():
    assert f.hover_electrical_power_w(800.0, 5.0) > f.hover_electrical_power_w(538.0, 5.0)
    assert f.thrust_to_weight_ratio(3236.0, 800.0) < f.thrust_to_weight_ratio(3236.0, 538.0)


def test_higher_c_rating_or_capacity_increases_max_current():
    assert f.max_battery_current(1300.0, 150.0) > f.max_battery_current(1300.0, 100.0)
    assert f.max_battery_current(1800.0, 100.0) > f.max_battery_current(1300.0, 100.0)


# ---------------------------------------------------------------------------
# Input guards (ValueError on non-positive inputs)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [0, -1, -6, 0.0, -0.5, True, "6", None])
def test_voltage_cell_guards(bad):
    with pytest.raises(ValueError):
        f.nominal_voltage(bad)
    with pytest.raises(ValueError):
        f.max_charge_voltage(bad)
    with pytest.raises(ValueError):
        f.battery_weight_g(1300.0, bad)


@pytest.mark.parametrize(
    "func,args",
    [
        (f.no_load_rpm, (0, 22.2)),
        (f.no_load_rpm, (1650, 0)),
        (f.no_load_rpm, (1650, -22.2)),
        (f.loaded_rpm, (0, 22.2)),
        (f.loaded_rpm, (1650, 0)),
        (f.loaded_rpm, (1650, 22.2, 0)),
        (f.max_battery_current, (0, 100)),
        (f.max_battery_current, (1300, -100)),
        (f.battery_energy_wh, (0, 22.2)),
        (f.battery_energy_wh, (1300, 0)),
        (f.battery_weight_g, (0, 6)),
        (f.battery_weight_g, (-1300, 6)),
        (f.theoretical_thrust_grams, (0, 4.6, 24908)),
        (f.theoretical_thrust_grams, (5.0, 0, 24908)),
        (f.theoretical_thrust_grams, (5.0, 4.6, 0)),
        (f.theoretical_thrust_grams, (5.0, 4.6, 24908, 0)),
        (f.adjusted_thrust_grams, (5.0, 4.6, 24908, 4, 0)),
        (f.thrust_to_weight_ratio, (0, 538)),
        (f.thrust_to_weight_ratio, (3236, 0)),
        (f.hover_throttle_ratio, (0, 3236)),
        (f.hover_throttle_ratio, (538, 0)),
        (f.prop_disk_area_m2, (0, 4)),
        (f.prop_disk_area_m2, (5.0, 0)),
        (f.ideal_hover_power_w, (0, 5.0)),
        (f.ideal_hover_power_w, (538, 0)),
        (f.hover_electrical_power_w, (0, 5.0)),
        (f.hover_electrical_power_w, (538, 0)),
        (f.hover_electrical_power_w, (538, 5.0, 4, 0)),
        (f.wot_electrical_power_w, (0, 5.0)),
        (f.wot_electrical_power_w, (3236, 0)),
        (f.wot_electrical_power_w, (3236, 5.0, 4, 0)),
        (f.current_from_power, (100, 0)),
        (f.current_from_power, (100, -22.2)),
        (f.flight_time_min, (0, 22.2, 140)),
        (f.flight_time_min, (1300, 0, 140)),
        (f.flight_time_min, (1300, 22.2, 0)),
        (f.flight_time_min, (1300, 22.2, 140, 0)),
        (f.range_km, (-1.0, 5.0)),
        (f.range_km, (15.0, -5.0)),
        (f.range_km, (15.0, 5.0, -0.2)),
        (f.prop_tip_speed_mps, (0, 24908)),
        (f.prop_tip_speed_mps, (5.0, 0)),
        (f.tip_speed_mach, (-1.0,)),
    ],
)
def test_non_positive_inputs_raise_value_error(func, args):
    with pytest.raises(ValueError):
        func(*args)


@pytest.mark.parametrize(
    "func,args",
    [
        (f.loaded_rpm, (1650, 22.2, 2.0)),
        (f.hover_electrical_power_w, (538, 5.0, 4, 1.5)),
        (f.wot_electrical_power_w, (3236, 5.0, 4, 1.5)),
        (f.flight_time_min, (1300, 22.2, 140, 1.5)),
        (f.range_km, (15.0, 5.0, 1.0)),
    ],
)
def test_unphysical_fraction_guards(func, args):
    with pytest.raises(ValueError):
        func(*args)
