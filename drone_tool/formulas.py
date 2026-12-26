"""Pure physics/empirical calculation functions for FPV drone sizing.

Every function is pure (no I/O, no global mutable state) and documented by the
matching section name in docs/FORMULAS.md.
"""

import math

# Constants (see docs/FORMULAS.md §1)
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


def _require_positive(name: str, value: float) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{name} must be a positive number, got {value!r}.")


def _require_non_negative(name: str, value: float) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{name} must be a non-negative number, got {value!r}.")


def nominal_voltage(cells: int) -> float:
    """Nominal battery voltage (FORMULAS.md §2)."""
    if not isinstance(cells, int) or isinstance(cells, bool) or cells <= 0:
        raise ValueError(f"cells must be a positive integer, got {cells!r}.")
    return CELL_NOMINAL_V * cells


def max_charge_voltage(cells: int) -> float:
    """Maximum charge voltage (FORMULAS.md §2)."""
    if not isinstance(cells, int) or isinstance(cells, bool) or cells <= 0:
        raise ValueError(f"cells must be a positive integer, got {cells!r}.")
    return CELL_MAX_V * cells


def no_load_rpm(kv: float, voltage: float) -> float:
    """No-load motor RPM (FORMULAS.md §3)."""
    _require_positive("kv", kv)
    _require_positive("voltage", voltage)
    return kv * voltage


def loaded_rpm(kv: float, voltage: float, load_factor: float = LOADED_RPM_FACTOR) -> float:
    """Estimated RPM under propeller load (FORMULAS.md §3)."""
    _require_positive("kv", kv)
    _require_positive("voltage", voltage)
    _require_positive("load_factor", load_factor)
    if load_factor > 1.5:
        # Guard against nonsensical factors; >1 is physically unlikely but allow small margin.
        raise ValueError(f"load_factor must be realistic (<= 1.5), got {load_factor!r}.")
    return load_factor * kv * voltage


def max_battery_current(capacity_mah: float, c_rating: float) -> float:
    """Maximum continuous battery current (FORMULAS.md §2)."""
    _require_positive("capacity_mah", capacity_mah)
    _require_positive("c_rating", c_rating)
    return (capacity_mah / 1000.0) * c_rating


def battery_energy_wh(capacity_mah: float, voltage: float) -> float:
    """Stored battery energy (FORMULAS.md §2)."""
    _require_positive("capacity_mah", capacity_mah)
    _require_positive("voltage", voltage)
    return (capacity_mah / 1000.0) * voltage


def battery_weight_g(capacity_mah: float, cells: int) -> float:
    """Estimated battery mass (FORMULAS.md §2)."""
    _require_positive("capacity_mah", capacity_mah)
    if not isinstance(cells, int) or isinstance(cells, bool) or cells <= 0:
        raise ValueError(f"cells must be a positive integer, got {cells!r}.")
    return BATTERY_G_PER_MAH_CELL * capacity_mah * cells


def theoretical_thrust_grams(
    prop_diameter_in: float, prop_pitch_in: float, rpm: float, motor_count: int = 4
) -> float:
    """Theoretical static thrust (FORMULAS.md §3).

    Uses the existing empirical relation from main.py:
    T [g] = n * 28.35 * P * D^3 * RPM^2 * 1e-10
    """
    _require_positive("prop_diameter_in", prop_diameter_in)
    _require_positive("prop_pitch_in", prop_pitch_in)
    _require_positive("rpm", rpm)
    if not isinstance(motor_count, int) or isinstance(motor_count, bool) or motor_count <= 0:
        raise ValueError(f"motor_count must be a positive integer, got {motor_count!r}.")
    return (
        motor_count
        * GRAMS_PER_OUNCE
        * prop_pitch_in
        * (prop_diameter_in ** 3)
        * (rpm ** 2)
        * THRUST_COEFF
    )


def adjusted_thrust_grams(
    prop_diameter_in: float,
    prop_pitch_in: float,
    rpm: float,
    motor_count: int = 4,
    efficiency: float = THRUST_EFFICIENCY,
) -> float:
    """Adjusted (estimated) static thrust (FORMULAS.md §3)."""
    _require_positive("efficiency", efficiency)
    if efficiency > 1.5:
        raise ValueError(f"efficiency must be realistic (<= 1.5), got {efficiency!r}.")
    return efficiency * theoretical_thrust_grams(
        prop_diameter_in, prop_pitch_in, rpm, motor_count=motor_count
    )


def thrust_to_weight_ratio(thrust_g: float, weight_g: float) -> float:
    """Thrust-to-weight ratio (FORMULAS.md §3)."""
    _require_positive("thrust_g", thrust_g)
    _require_positive("weight_g", weight_g)
    return thrust_g / weight_g


def hover_throttle_ratio(weight_g: float, max_thrust_g: float) -> float:
    """Hover throttle fraction (FORMULAS.md §3).

    May be > 1 to signal inability to hover; callers interpret it.
    """
    _require_positive("weight_g", weight_g)
    _require_positive("max_thrust_g", max_thrust_g)
    return weight_g / max_thrust_g


def prop_disk_area_m2(prop_diameter_in: float, motor_count: int = 4) -> float:
    """Total propeller disk area (FORMULAS.md §4)."""
    _require_positive("prop_diameter_in", prop_diameter_in)
    if not isinstance(motor_count, int) or isinstance(motor_count, bool) or motor_count <= 0:
        raise ValueError(f"motor_count must be a positive integer, got {motor_count!r}.")
    radius_m = (prop_diameter_in * INCH_TO_METER) / 2.0
    return motor_count * math.pi * (radius_m ** 2)


def ideal_hover_power_w(weight_g: float, prop_diameter_in: float, motor_count: int = 4) -> float:
    """Ideal (momentum-theory) hover power (FORMULAS.md §4)."""
    _require_positive("weight_g", weight_g)
    weight_n = (weight_g / 1000.0) * GRAVITY_M_S2
    area_m2 = prop_disk_area_m2(prop_diameter_in, motor_count=motor_count)
    return (weight_n ** 1.5) / math.sqrt(2.0 * AIR_DENSITY_KG_M3 * area_m2)


def hover_electrical_power_w(
    weight_g: float,
    prop_diameter_in: float,
    motor_count: int = 4,
    combined_efficiency: float = HOVER_COMBINED_EFFICIENCY,
) -> float:
    """Electrical hover power (FORMULAS.md §4)."""
    _require_positive("combined_efficiency", combined_efficiency)
    if combined_efficiency > 1.0:
        raise ValueError(f"combined_efficiency must be <= 1.0, got {combined_efficiency!r}.")
    return ideal_hover_power_w(weight_g, prop_diameter_in, motor_count=motor_count) / combined_efficiency


def wot_electrical_power_w(
    max_thrust_g: float,
    prop_diameter_in: float,
    motor_count: int = 4,
    combined_efficiency: float = HOVER_COMBINED_EFFICIENCY,
) -> float:
    """Electrical power at full throttle (WOT) (FORMULAS.md §4).

    Applies momentum theory to the maximum estimated thrust to get an upper-bound
    power/current draw for battery C-rating and ESC selection.
    """
    _require_positive("max_thrust_g", max_thrust_g)
    _require_positive("combined_efficiency", combined_efficiency)
    if combined_efficiency > 1.0:
        raise ValueError(f"combined_efficiency must be <= 1.0, got {combined_efficiency!r}.")
    thrust_n = (max_thrust_g / 1000.0) * GRAVITY_M_S2
    area_m2 = prop_disk_area_m2(prop_diameter_in, motor_count=motor_count)
    ideal_w = (thrust_n ** 1.5) / math.sqrt(2.0 * AIR_DENSITY_KG_M3 * area_m2)
    return ideal_w / combined_efficiency


def current_from_power(power_w: float, voltage: float) -> float:
    """Current from power (FORMULAS.md §4)."""
    _require_non_negative("power_w", power_w)
    _require_positive("voltage", voltage)
    return power_w / voltage


def flight_time_min(
    capacity_mah: float,
    voltage: float,
    power_w: float,
    usable_fraction: float = USABLE_BATTERY_FRACTION,
) -> float:
    """Estimated flight time in minutes (FORMULAS.md §4)."""
    _require_positive("capacity_mah", capacity_mah)
    _require_positive("voltage", voltage)
    _require_positive("power_w", power_w)
    _require_positive("usable_fraction", usable_fraction)
    if usable_fraction > 1.0:
        raise ValueError(f"usable_fraction must be <= 1.0, got {usable_fraction!r}.")
    energy_wh = battery_energy_wh(capacity_mah, voltage)
    return 60.0 * usable_fraction * energy_wh / power_w


def range_km(
    speed_mps: float,
    flight_time_minutes: float,
    reserve_fraction: float = RANGE_RESERVE_FRACTION,
) -> float:
    """Estimated one-way range in km (FORMULAS.md §4)."""
    _require_non_negative("speed_mps", speed_mps)
    _require_non_negative("flight_time_minutes", flight_time_minutes)
    _require_non_negative("reserve_fraction", reserve_fraction)
    if reserve_fraction >= 1.0:
        raise ValueError(f"reserve_fraction must be < 1.0, got {reserve_fraction!r}.")
    return speed_mps * (flight_time_minutes * 60.0) * (1.0 - reserve_fraction) / 1000.0


def prop_tip_speed_mps(prop_diameter_in: float, rpm: float) -> float:
    """Propeller tip speed in m/s (FORMULAS.md §3)."""
    _require_positive("prop_diameter_in", prop_diameter_in)
    _require_positive("rpm", rpm)
    diameter_m = prop_diameter_in * INCH_TO_METER
    return math.pi * diameter_m * rpm / 60.0


def tip_speed_mach(tip_speed_mps: float) -> float:
    """Propeller tip speed as Mach number (FORMULAS.md §3)."""
    _require_non_negative("tip_speed_mps", tip_speed_mps)
    return tip_speed_mps / SPEED_OF_SOUND_M_S
