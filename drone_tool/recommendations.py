"""Sizing algorithm: MissionRequirements -> Recommendation."""

from __future__ import annotations

from typing import Iterable

from .catalog import (
    BATTERY_C_STEPS,
    BATTERY_MAH_STEPS,
    ESC_A_STEPS,
    GOAL_PROFILES,
    SIZE_CATALOG,
    VTX_POWER_STEPS_MW,
)
from .formulas import (
    adjusted_thrust_grams,
    battery_weight_g,
    current_from_power,
    flight_time_min,
    hover_electrical_power_w,
    hover_throttle_ratio,
    loaded_rpm as calc_loaded_rpm,
    max_battery_current,
    no_load_rpm as calc_no_load_rpm,
    nominal_voltage,
    prop_tip_speed_mps as calc_prop_tip_speed_mps,
    range_km as calc_range_km,
    thrust_to_weight_ratio,
    tip_speed_mach,
    wot_electrical_power_w,
)
from .models import (
    ComponentSpec,
    Goal,
    MissionRequirements,
    Performance,
    Recommendation,
    WeightConstraint,
)


def nearest_step(value: float, steps: tuple) -> float:
    """Return the closest value from a sorted numeric steps tuple (ties round up)."""
    if not steps:
        raise ValueError("steps must not be empty")
    # Use min with key (distance, value) so ties pick the higher value (round up).
    return min(steps, key=lambda s: (abs(float(s) - float(value)), -float(s)))


def format_prop_code(diameter_in: float, pitch_in: float) -> str:
    """Return a 4-digit FPV prop size code like 3525 (3.5x2.5) or 5043 (5.0x4.3)."""
    if diameter_in <= 0 or pitch_in <= 0:
        raise ValueError(
            f"Prop diameter and pitch must be positive, got diameter={diameter_in!r}, pitch={pitch_in!r}."
        )
    if diameter_in < 10:
        diameter_code = f"{int(round(diameter_in * 10)):02d}"
    else:
        diameter_code = f"{int(round(diameter_in)):02d}"
    pitch_code = f"{int(round(pitch_in * 10)):02d}"
    return diameter_code + pitch_code


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def auto_vtx_power_mw(range_km: float, goal: Goal) -> int:
    """Choose VTX power from target range with goal-based caps.

    Returns a value from VTX_POWER_STEPS_MW.
    """
    if range_km < 0:
        raise ValueError(f"range_km must be >= 0, got {range_km!r}.")

    if range_km < 0.5:
        power = 100
    elif range_km < 1.5:
        power = 200
    elif range_km < 3:
        power = 400
    elif range_km < 5:
        power = 600
    elif range_km < 8:
        power = 800
    elif range_km < 12:
        power = 1000
    else:
        power = 1600

    # Goal caps
    if goal == Goal.RACING:
        power = min(power, 200)
    elif goal == Goal.FREESTYLE:
        power = min(power, 600)
    elif goal == Goal.CINEMATIC:
        power = min(power, 800)
    # LONG_RANGE and ALL_ROUND: no extra cap beyond range-based selection.

    # Ensure in allowed steps (it should be by construction)
    if power not in VTX_POWER_STEPS_MW:
        power = int(nearest_step(power, VTX_POWER_STEPS_MW))
    return int(power)


def _format_prop(diameter_in: float, pitch_in: float, blades: int) -> str:
    """Backward-compatible prop formatter (kept for internal reuse)."""
    def fmt(v: float) -> str:
        # keep one decimal when meaningful, else integer-like
        if abs(v - round(v)) < 1e-9:
            return str(int(round(v)))
        return f"{v:.1f}".rstrip("0").rstrip(".")

    return f"{fmt(diameter_in)}x{fmt(pitch_in)}x{blades}"


def recommend(requirements: MissionRequirements) -> Recommendation:
    """Compute a component recommendation from mission requirements."""
    # Step 1: validate (dataclass also validates) and load catalog/profile
    if not isinstance(requirements, MissionRequirements):
        raise ValueError("requirements must be a MissionRequirements instance.")
    req = requirements
    catalog = SIZE_CATALOG[req.size]
    profile = GOAL_PROFILES[req.goal]

    # Step 2: prop geometry and Kv
    diameter = float(catalog["prop_diameter_in"])
    pitch = max(1.0, float(catalog["prop_pitch_in"]) + float(profile["pitch_delta_in"]))
    kv = int(round((float(catalog["motor_kv"]) * float(profile["kv_factor"])) / 50.0) * 50)

    # Step 3: battery cells and nominal voltage
    cells = int(catalog["battery_cells"])
    voltage = nominal_voltage(cells)

    # Step 4: iterative capacity sizing (4 iterations)
    capacity_mah = float(catalog["battery_mah"])
    motor_count = int(req.motor_count)
    total_weight = float(catalog["base_weight_g"]) + battery_weight_g(capacity_mah, cells) + float(req.payload_g)
    average_power = (
        hover_electrical_power_w(total_weight, diameter, motor_count=motor_count)
        * float(profile["mission_power_factor"])
    )
    achieved_time = flight_time_min(capacity_mah, voltage, average_power)

    for _ in range(4):
        total_weight = (
            float(catalog["base_weight_g"]) + battery_weight_g(capacity_mah, cells) + float(req.payload_g)
        )
        average_power = (
            hover_electrical_power_w(total_weight, diameter, motor_count=motor_count)
            * float(profile["mission_power_factor"])
        )
        achieved_time = flight_time_min(capacity_mah, voltage, average_power)
        # Guard against degenerate achieved_time (should not happen with validated inputs)
        if achieved_time <= 0:
            achieved_time = 0.1
        ratio = _clamp(float(req.autonomy_min) / achieved_time, 0.5, 2.0)
        capacity_mah = float(nearest_step(capacity_mah * ratio, BATTERY_MAH_STEPS))
        capacity_mah = _clamp(capacity_mah, 450.0, 10000.0)
        # Snap again after clamp in case clamp produced non-step
        capacity_mah = float(nearest_step(capacity_mah, BATTERY_MAH_STEPS))

    # Step 5: final recompute
    total_weight = float(catalog["base_weight_g"]) + battery_weight_g(capacity_mah, cells) + float(req.payload_g)
    n_rpm = calc_no_load_rpm(kv, voltage)
    l_rpm = calc_loaded_rpm(kv, voltage)
    max_thrust = adjusted_thrust_grams(diameter, pitch, l_rpm, motor_count=motor_count)
    tw = thrust_to_weight_ratio(max_thrust, total_weight)
    hover_thr = hover_throttle_ratio(total_weight, max_thrust)
    hover_power = hover_electrical_power_w(total_weight, diameter, motor_count=motor_count)
    average_power = hover_power * float(profile["mission_power_factor"])
    achieved_time = flight_time_min(capacity_mah, voltage, average_power)

    # Step 6: WOT power/current and electrical component selection
    # WOT current depends on thrust/prop/voltage, not on capacity, so it is
    # constant while the battery capacity is adjusted below.
    wot_power = wot_electrical_power_w(max_thrust, diameter, motor_count=motor_count)
    wot_current_total = current_from_power(wot_power, voltage)
    wot_current_per_motor = wot_current_total / motor_count

    def _select_c_rating(cap_mah: float) -> float:
        min_c_by_wot = 1.25 * wot_current_total / (cap_mah / 1000.0)
        c_candidate = max(float(catalog["battery_c_rating"]), min_c_by_wot)
        return float(nearest_step(c_candidate, BATTERY_C_STEPS))

    c_rating = _select_c_rating(capacity_mah)
    battery_max_a = max_battery_current(capacity_mah, c_rating)

    # Ladders saturate at 180 C / 10000 mAh: if even the top C step cannot cover
    # WOT current, raise capacity to the next standard step until the pack can.
    if battery_max_a < wot_current_total:
        for step in BATTERY_MAH_STEPS:
            if step < capacity_mah:
                continue
            capacity_mah = float(step)
            c_rating = _select_c_rating(capacity_mah)
            battery_max_a = max_battery_current(capacity_mah, c_rating)
            if battery_max_a >= wot_current_total:
                break

    # Recompute final mass / endurance with the electrically viable capacity.
    total_weight = float(catalog["base_weight_g"]) + battery_weight_g(capacity_mah, cells) + float(req.payload_g)
    tw = thrust_to_weight_ratio(max_thrust, total_weight)
    hover_thr_raw = hover_throttle_ratio(total_weight, max_thrust)
    hover_thr = min(1.0, hover_thr_raw)  # reported in 0..1; raw ratio drives warnings
    hover_power = hover_electrical_power_w(total_weight, diameter, motor_count=motor_count)
    average_power = hover_power * float(profile["mission_power_factor"])
    achieved_time = flight_time_min(capacity_mah, voltage, average_power)

    # ESC selection: >= 1.25 * WOT per motor and >= 1.1 * battery-per-motor capability
    min_esc_by_wot = 1.25 * wot_current_per_motor
    min_esc_by_batt = 1.1 * (battery_max_a / motor_count)
    esc_candidate = max(float(catalog["esc_base_a"]), min_esc_by_wot, min_esc_by_batt)
    esc_a = int(nearest_step(esc_candidate, ESC_A_STEPS))

    # Step 7: cruise speed, range, VTX
    cruise_speed = float(catalog["cruise_speed_mps"]) * float(profile["speed_factor"])
    estimated_range = calc_range_km(cruise_speed, achieved_time)
    vtx_power_mw = (
        int(req.vtx_power_mw)
        if req.vtx_power_mw is not None
        else auto_vtx_power_mw(float(req.range_km), req.goal)
    )

    # Step 8: components
    blades = int(profile["blades"])
    prop_code = format_prop_code(diameter, pitch)
    prop_name = f"{prop_code} {blades}-blade propeller"
    prop_specs = f"Code {prop_code}, Diameter {diameter:.2f} in, pitch {pitch:.2f} in, {blades}-blade"
    prop_rationale = (
        f"Matches {catalog['label']} class; pitch adjusted by {profile['pitch_delta_in']:+.1f} in for {profile['label'].lower()}."
    )

    motor_name = f"{catalog['motor_stator']} {kv} Kv brushless motor"
    motor_specs = f"Stator {catalog['motor_stator']}, {kv} Kv, {cells}S target, {motor_count} motors"
    motor_rationale = (
        f"Kv scaled x{profile['kv_factor']:.2f} from class baseline for {profile['label'].lower()} response/efficiency."
    )

    esc_name = f"{esc_a} A ESC (4-in-1 or individual)"
    esc_specs = f"Continuous >= {esc_a} A, supports {cells}S LiPo"
    esc_rationale = (
        f"Margin over WOT draw (~{wot_current_per_motor:.1f} A/motor) and battery delivery capability."
    )

    fc_name = f"{catalog['fc_size']} flight controller"
    fc_specs = f"Mounting {catalog['fc_size']}, {cells}S capable BEC, gyro/OSD as needed"
    fc_rationale = f"Standard mounting size for {catalog['label']} frames."

    batt_name = f"{cells}S LiPo {int(capacity_mah)} mAh {c_rating}C"
    batt_specs = (
        f"{cells}S ({voltage:.1f} V nominal), {int(capacity_mah)} mAh, {c_rating}C, "
        f"~{battery_weight_g(capacity_mah, cells):.0f} g, max {battery_max_a:.1f} A"
    )
    batt_rationale = (
        f"Sized iteratively for ~{req.autonomy_min:.1f} min target (estimated {achieved_time:.2f} min)."
    )

    if vtx_power_mw == 0:
        vtx_name = "No VTX (receiver/LOS only)"
        vtx_specs = "0 mW (disabled by user selection)"
        vtx_rationale = "User selected no VTX; use only where legally/permitted and safe."
    else:
        vtx_name = f"Video transmitter {vtx_power_mw} mW"
        vtx_specs = f"Adjustable up to {vtx_power_mw} mW, antenna matched to band"
        vtx_rationale = (
            f"Selected for target range {req.range_km:.2f} km and {profile['label'].lower()} profile; respect local regulations."
        )

    camera_name = "FPV camera (or payload camera)"
    if req.payload_g > 0:
        camera_specs = f"Payload budget {req.payload_g:.0f} g included in mass estimate"
        camera_rationale = "Payload mass is included in thrust, power and endurance estimates."
    else:
        camera_specs = "Low-latency FPV camera; HD recording optional per goal"
        camera_rationale = "Choose camera by goal (light micro cam for whoop, HD/action cam for cinematic as weight allows)."

    rx_name = "Radio receiver (ELRS/Crossfire/FrSky etc.)"
    rx_specs = "Control link matched to range goal; antenna placement clear of carbon/props"
    rx_rationale = "Reliable control link; range depends on protocol, antennas and installation."

    frame_name = f"{catalog['label']} frame"
    frame_specs = f"~{catalog['frame_diagonal_mm']} mm diagonal, {catalog['fc_size']} stack mount"
    frame_rationale = f"Frame class matches requested size ({catalog['label']})."

    components = [
        ComponentSpec("Frame", frame_name, frame_specs, frame_rationale),
        ComponentSpec("Propellers", prop_name, prop_specs, prop_rationale),
        ComponentSpec("Motors", motor_name, motor_specs, motor_rationale),
        ComponentSpec("ESC", esc_name, esc_specs, esc_rationale),
        ComponentSpec("Flight controller", fc_name, fc_specs, fc_rationale),
        ComponentSpec("Battery", batt_name, batt_specs, batt_rationale),
        ComponentSpec("VTX", vtx_name, vtx_specs, vtx_rationale),
        ComponentSpec("Camera", camera_name, camera_specs, camera_rationale),
        ComponentSpec("Radio receiver", rx_name, rx_specs, rx_rationale),
    ]

    # Step 9: warnings
    warnings: list[str] = []
    target_tw = float(profile["target_tw"])
    # For sub-250 micro builds, allow the physically realistic T/W envelope for
    # tiny whoops (small props/cells make generic targets overly strict).
    effective_target_tw = target_tw
    if req.weight_constraint == WeightConstraint.SUB_250 and req.size.name == "WHOOP_65":
        effective_target_tw = min(target_tw, 2.5)
    if tw < effective_target_tw:
        warnings.append(
            f"Thrust-to-weight {tw:.2f} is below target {effective_target_tw:.2f} for {profile['label'].lower()}. "
            "Consider smaller prop pitch, higher Kv, lighter build, or more cells."
        )
    if hover_thr_raw > 0.8:
        warnings.append(
            f"Hover throttle is {min(1.0, hover_thr_raw)*100:.0f}% (> 80%). The build may be too heavy to fly safely; "
            "reduce weight/payload or increase thrust (prop/Kv/cells)."
        )
    tip_mps = calc_prop_tip_speed_mps(diameter, l_rpm)
    tip_mach = tip_speed_mach(tip_mps)
    if tip_mach > 0.85:
        warnings.append(
            f"Prop tip speed is {tip_mach:.2f} Mach (> 0.85). Consider a smaller prop or lower Kv."
        )
    if battery_max_a < wot_current_total:
        warnings.append(
            f"Battery max current ({battery_max_a:.1f} A) is below WOT total current ({wot_current_total:.1f} A). "
            "Use a higher C-rating or larger capacity."
        )
    if float(esc_a) < wot_current_per_motor:
        warnings.append(
            f"ESC rating ({esc_a} A) is below WOT per-motor current ({wot_current_per_motor:.1f} A). "
            "Use a higher-rated ESC."
        )
    if achieved_time < 0.85 * float(req.autonomy_min):
        warnings.append(
            f"Estimated flight time {achieved_time:.2f} min is below 85% of target {req.autonomy_min:.2f} min. "
            "Use a larger battery, lower payload, or a more efficient setup."
        )
    if float(req.range_km) > estimated_range:
        warnings.append(
            f"Target range {req.range_km:.2f} km exceeds estimated one-way range {estimated_range:.2f} km "
            "at this speed/endurance. Increase capacity, lower cruise speed, or use a more efficient setup."
        )
    base_plus_batt = float(catalog["base_weight_g"]) + battery_weight_g(capacity_mah, cells)
    if float(req.payload_g) > 0.4 * base_plus_batt:
        warnings.append(
            f"Payload {req.payload_g:.0f} g is heavy (> 40% of base+battery {base_plus_batt:.0f} g). "
            "Expect reduced agility, endurance and higher hover throttle."
        )
    if req.weight_constraint == WeightConstraint.SUB_250 and total_weight > 250.0:
        warnings.append(
            f"Estimated AUW {total_weight:.1f} g exceeds 250 g sub-250 limit. "
            "Reduce battery/payload/size or choose a smaller class."
        )

    # Step 10: verdict and summary
    verdict = "REVIEW" if warnings else "OK"
    summary = (
        f"{catalog['label']} / {profile['label']}: {cells}S {int(capacity_mah)} mAh, "
        f"{prop_code} {blades}-blade props, {kv} Kv motors. "
        f"Estimated T/W {tw:.2f}, flight {achieved_time:.2f} min, range {estimated_range:.2f} km."
    )

    perf = Performance(
        estimated_weight_g=total_weight,
        no_load_rpm=n_rpm,
        loaded_rpm=l_rpm,
        max_thrust_g=max_thrust,
        thrust_to_weight=tw,
        hover_throttle=hover_thr,
        battery_voltage_nominal_v=voltage,
        battery_max_current_a=battery_max_a,
        wot_current_total_a=wot_current_total,
        wot_current_per_motor_a=wot_current_per_motor,
        hover_power_w=hover_power,
        average_power_w=average_power,
        estimated_flight_time_min=achieved_time,
        estimated_range_km=estimated_range,
        prop_tip_speed_mps=tip_mps,
        prop_tip_speed_mach=tip_mach,
    )

    # Step 11: assemble recommendation
    return Recommendation(
        requirements=req,
        components=components,
        performance=perf,
        warnings=warnings,
        verdict=verdict,
        summary=summary,
    )
