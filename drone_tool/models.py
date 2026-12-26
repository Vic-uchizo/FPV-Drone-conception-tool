"""Data models for the FPV drone conception tool."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class DroneSize(str, Enum):
    WHOOP_65 = "WHOOP_65"
    MICRO_2 = "MICRO_2"
    INCH_3 = "INCH_3"
    INCH_4 = "INCH_4"
    INCH_5 = "INCH_5"
    INCH_6 = "INCH_6"
    INCH_7 = "INCH_7"
    INCH_10 = "INCH_10"


class Goal(str, Enum):
    FREESTYLE = "FREESTYLE"
    RACING = "RACING"
    CINEMATIC = "CINEMATIC"
    LONG_RANGE = "LONG_RANGE"
    ALL_ROUND = "ALL_ROUND"


# Allowed VTX power steps (mw). 0 means "no VTX" and is only valid when explicitly selected.
_VTX_ALLOWED_MW = {0, 100, 200, 400, 600, 800, 1000, 1600}


@dataclass
class MissionRequirements:
    size: DroneSize
    goal: Goal
    autonomy_min: float
    range_km: float
    payload_g: float
    vtx_power_mw: Optional[int]
    motor_count: int = 4

    def __post_init__(self) -> None:
        if not isinstance(self.size, DroneSize):
            raise ValueError(f"Invalid drone size: {self.size!r}. Must be a DroneSize enum value.")
        if not isinstance(self.goal, Goal):
            raise ValueError(f"Invalid goal: {self.goal!r}. Must be a Goal enum value.")
        if not isinstance(self.autonomy_min, (int, float)) or self.autonomy_min <= 0:
            raise ValueError(
                f"Target autonomy must be greater than 0 minutes, got {self.autonomy_min!r}."
            )
        if not isinstance(self.range_km, (int, float)) or self.range_km < 0:
            raise ValueError(
                f"Target range must be 0 km or greater, got {self.range_km!r}."
            )
        if not isinstance(self.payload_g, (int, float)) or self.payload_g < 0:
            raise ValueError(
                f"Payload must be 0 g or greater, got {self.payload_g!r}."
            )
        if not isinstance(self.motor_count, int) or self.motor_count != 4:
            raise ValueError(
                f"Motor count must be 4 for this tool, got {self.motor_count!r}."
            )
        if self.vtx_power_mw is not None:
            if not isinstance(self.vtx_power_mw, int) or isinstance(self.vtx_power_mw, bool):
                raise ValueError(
                    f"VTX power must be an integer mW value or None for auto, got {self.vtx_power_mw!r}."
                )
            if self.vtx_power_mw not in _VTX_ALLOWED_MW:
                allowed = ", ".join(str(v) for v in sorted(_VTX_ALLOWED_MW))
                raise ValueError(
                    f"VTX power must be one of ({allowed}) mW or None for auto, got {self.vtx_power_mw!r}."
                )


@dataclass
class ComponentSpec:
    category: str
    name: str
    specs: str
    rationale: str


@dataclass
class Performance:
    estimated_weight_g: float
    no_load_rpm: float
    loaded_rpm: float
    max_thrust_g: float
    thrust_to_weight: float
    hover_throttle: float
    battery_voltage_nominal_v: float
    battery_max_current_a: float
    wot_current_total_a: float
    wot_current_per_motor_a: float
    hover_power_w: float
    average_power_w: float
    estimated_flight_time_min: float
    estimated_range_km: float
    prop_tip_speed_mps: float
    prop_tip_speed_mach: float


@dataclass
class Recommendation:
    requirements: MissionRequirements
    components: list[ComponentSpec] = field(default_factory=list)
    performance: Optional[Performance] = None
    warnings: list[str] = field(default_factory=list)
    verdict: str = "OK"
    summary: str = ""

    def format_report(self) -> str:
        req = self.requirements
        perf = self.performance
        lines: list[str] = []
        lines.append("=" * 72)
        lines.append("FPV DRONE CONCEPTION TOOL - RECOMMENDATION REPORT")
        lines.append("=" * 72)
        lines.append(f"Verdict: {self.verdict}")
        if self.summary:
            lines.append(f"Summary: {self.summary}")
        lines.append("")

        lines.append("[Mission requirements]")
        lines.append(f"  Drone size      : {req.size.value}")
        lines.append(f"  Goal            : {req.goal.value}")
        lines.append(f"  Autonomy target : {req.autonomy_min:.2f} min")
        lines.append(f"  Range target    : {req.range_km:.2f} km (one-way)")
        lines.append(f"  Payload         : {req.payload_g:.1f} g")
        lines.append(
            f"  VTX power       : {'Auto' if req.vtx_power_mw is None else f'{req.vtx_power_mw} mW'}"
        )
        lines.append(f"  Motor count     : {req.motor_count}")
        lines.append("")

        lines.append("[Recommended components]")
        # fixed-width table
        col_cat = 18
        col_name = 28
        header = f"  {'Category':<{col_cat}} {'Recommendation':<{col_name}} Specs / rationale"
        lines.append(header)
        lines.append("  " + "-" * (len(header) - 2))
        for c in self.components:
            # wrap rationale into specs line for simplicity
            first = f"  {c.category:<{col_cat}} {c.name:<{col_name}} {c.specs}"
            lines.append(first)
            if c.rationale:
                lines.append(f"  {'':<{col_cat}} {'':<{col_name}} -> {c.rationale}")
        lines.append("")

        if perf is not None:
            lines.append("[Performance estimate]")
            lines.append(f"  Estimated AUW            : {perf.estimated_weight_g:.1f} g")
            lines.append(f"  No-load RPM              : {perf.no_load_rpm:.0f} RPM")
            lines.append(f"  Loaded RPM (estimate)    : {perf.loaded_rpm:.0f} RPM")
            lines.append(f"  Max thrust (estimate)    : {perf.max_thrust_g:.1f} g")
            lines.append(f"  Thrust-to-weight         : {perf.thrust_to_weight:.2f} : 1")
            lines.append(f"  Hover throttle           : {perf.hover_throttle * 100:.1f} %")
            lines.append(f"  Battery nominal voltage  : {perf.battery_voltage_nominal_v:.1f} V")
            lines.append(f"  Battery max current      : {perf.battery_max_current_a:.1f} A")
            lines.append(f"  WOT current (total)      : {perf.wot_current_total_a:.1f} A")
            lines.append(f"  WOT current (per motor)  : {perf.wot_current_per_motor_a:.1f} A")
            lines.append(f"  Hover electrical power   : {perf.hover_power_w:.1f} W")
            lines.append(f"  Average mission power    : {perf.average_power_w:.1f} W")
            lines.append(f"  Estimated flight time    : {perf.estimated_flight_time_min:.2f} min")
            lines.append(f"  Estimated one-way range  : {perf.estimated_range_km:.2f} km")
            lines.append(
                f"  Prop tip speed           : {perf.prop_tip_speed_mps:.1f} m/s ({perf.prop_tip_speed_mach:.3f} Mach)"
            )
            lines.append("")

        lines.append("[Warnings / advice]")
        if self.warnings:
            for w in self.warnings:
                lines.append(f"  - WARNING: {w}")
        else:
            lines.append("  - OK: No critical warnings. Review the component choices before building.")
        lines.append("")

        lines.append("[Notes]")
        lines.append(
            "  Estimates are empirical/momentum-theory approximations for comparison only."
        )
        lines.append(
            "  Real results depend on prop/motor brand, ESC tuning, battery health, altitude,"
        )
        lines.append(
            "  temperature, wind and flying style. Bench-test and follow local VTX/VLOS rules."
        )
        lines.append("=" * 72)
        return "\n".join(lines)
