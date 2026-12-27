"""Data models for the FPV drone conception tool."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class DroneSize(str, Enum):
    WHOOP_65 = "WHOOP_65"
    MICRO_2 = "MICRO_2"
    INCH_3 = "INCH_3"
    INCH_3_5 = "INCH_3_5"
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


class WeightConstraint(str, Enum):
    SUB_250 = "SUB_250"
    OVER_250 = "OVER_250"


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
    weight_constraint: WeightConstraint = WeightConstraint.OVER_250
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
        if not isinstance(self.weight_constraint, WeightConstraint):
            raise ValueError(
                f"Invalid weight constraint: {self.weight_constraint!r}. Must be a WeightConstraint enum value."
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

    def _component_by_category(self, category: str) -> Optional[ComponentSpec]:
        for component in self.components:
            if component.category.lower() == category.lower():
                return component
        return None

    @staticmethod
    def _compact(text: str) -> str:
        return " ".join(text.replace("\n", " ").split()).strip()

    def _short_spec(self, category: str, component: Optional[ComponentSpec]) -> str:
        req = self.requirements
        perf = self.performance
        if component is None:
            return "-"

        specs = component.specs
        name = component.name
        if category == "Motors":
            # Example: "2207 1600 Kv brushless motor" -> "2207 1600Kv"
            parts = name.replace("brushless motor", "").strip().split()
            # expected: [stator, kv, 'Kv'] or similar
            stator = parts[0] if parts else ""
            kv_val = ""
            for p in parts[1:]:
                cleaned = p.replace("Kv", "").replace("KV", "").replace("kv", "").strip()
                if cleaned.isdigit():
                    kv_val = cleaned
                    break
            if stator and kv_val:
                return f"{stator} {kv_val}Kv"
            return self._compact(name)
        if category == "FC":
            mount = specs.split(",", 1)[0].replace("Mounting ", "").strip()
            return mount or self._compact(name)
        if category == "ESC":
            # "Continuous >= 35 A, supports 6S LiPo" -> "35A 4in1"
            amps = ""
            for token in specs.replace(">=", " ").replace(",", " ").split():
                if token.isdigit():
                    amps = token
                    break
            kind = "4in1" if "4-in-1" in name else "ESC"
            return f"{amps}A {kind}" if amps else self._compact(name)
        if category == "Battery":
            # "6S LiPo 1300 mAh 100C" -> "6S 1300mAh 100C"
            p = name.split()
            if len(p) >= 5:
                return f"{p[0]} {p[2]}mAh {p[4]}"
            return self._compact(name.replace("LiPo", ""))
        if category == "Prop":
            # "3530 3-blade propeller" -> "3530 3-blade" (fallback keeps old style readable)
            parts = name.replace("propeller", "").strip().split()
            prop_code = parts[0] if parts else ""
            blades = ""
            for chunk in specs.split(","):
                chunk = chunk.strip().lower()
                if chunk.endswith("-blade"):
                    blades = chunk.split("-", 1)[0].strip()
                    break
            if not blades:
                for part in parts:
                    if part.endswith("-blade"):
                        blades = part.split("-", 1)[0]
                        break
            if prop_code and blades.isdigit():
                return f"{prop_code} {blades}-blade"
            return self._compact(name.replace("propeller", ""))
        if category == "Frame":
            # "~220 mm diagonal..." -> "220mm"
            for token in specs.replace("~", "").replace(",", " ").split():
                if token.isdigit():
                    return f"{token}mm"
            return self._compact(name)
        if category == "VTX":
            if "No VTX" in name or specs.startswith("0 mW"):
                return "None"
            for token in name.split():
                if token.isdigit():
                    return f"{token}mW"
            return self._compact(name)
        if category == "RX":
            return "ELRS 2.4G" if "ELRS" in specs or "ELRS" in name else "Radio RX"
        if category == "Camera":
            if req.payload_g > 0:
                return f"Payload {req.payload_g:.0f}g"
            return "FPV camera"
        return self._compact(specs) or self._compact(name)

    def _report_header_lines(self) -> list[str]:
        lines: list[str] = []
        lines.append("=" * 72)
        lines.append("FPV DRONE CONCEPTION TOOL - RECOMMENDATION REPORT")
        lines.append("=" * 72)
        doable = self.verdict == "OK"
        lines.append(f"DOABLE: {'YES' if doable else 'NO'}")
        lines.append(f"Verdict: {self.verdict}")
        if self.summary:
            lines.append(f"Summary: {self.summary}")
        lines.append("")
        if doable:
            lines.append("Why: This configuration is feasible based on the current estimates.")
        else:
            lines.append("Why:")
            if self.warnings:
                for w in self.warnings:
                    lines.append(f"  - {w}")
            else:
                lines.append("  - Review required (no specific warning recorded).")
        lines.append("")
        return lines

    def _quick_table_lines(self) -> list[str]:
        lines: list[str] = []
        lines.append("[Recommended components]")
        lines.append("  (Quick spec table)")
        row_order = ["Motors", "FC", "ESC", "Battery", "Prop", "Frame", "VTX", "RX", "Camera"]
        category_map = {
            "Motors": "Motors",
            "FC": "Flight controller",
            "ESC": "ESC",
            "Battery": "Battery",
            "Prop": "Propellers",
            "Frame": "Frame",
            "VTX": "VTX",
            "RX": "Radio receiver",
            "Camera": "Camera",
        }
        col_item = 10
        lines.append(f"  {'Element':<{col_item}} Spec")
        lines.append(f"  {'-' * col_item} {'-' * 52}")
        for row_name in row_order:
            component = self._component_by_category(category_map[row_name])
            lines.append(f"  {row_name:<{col_item}} {self._short_spec(row_name, component)}")
        lines.append("")
        return lines

    def _performance_lines(self) -> list[str]:
        req = self.requirements
        perf = self.performance
        if perf is None:
            return []
        weight_constraint = getattr(req, "weight_constraint", None)
        weight_constraint_label = (
            getattr(weight_constraint, "value", str(weight_constraint))
            if weight_constraint is not None
            else "OVER_250"
        )
        sub_250 = str(weight_constraint_label) == "SUB_250"
        limit_ok = (not sub_250) or (perf.estimated_weight_g <= 250.0)
        limit_text = "OK (<= 250 g)" if (sub_250 and limit_ok) else ("OVER 250 g limit" if sub_250 else "No 250 g limit")
        return [
            "[Performance estimate]",
            f"  Drone weight (estimated) : {perf.estimated_weight_g:.1f} g",
            f"  Weight limit status      : {limit_text}",
            f"  Thrust-to-weight         : {perf.thrust_to_weight:.2f} : 1",
            f"  Hover throttle           : {perf.hover_throttle * 100:.1f} %",
            f"  Estimated flight time    : {perf.estimated_flight_time_min:.2f} min",
            f"  Estimated one-way range  : {perf.estimated_range_km:.2f} km",
            f"  Battery max current      : {perf.battery_max_current_a:.1f} A",
            f"  WOT current (total)      : {perf.wot_current_total_a:.1f} A",
            f"  WOT current (per motor)  : {perf.wot_current_per_motor_a:.1f} A",
            f"  Electrical margins       : battery {perf.battery_max_current_a - perf.wot_current_total_a:+.1f} A, ESC/motor margin see details",
            "",
        ]

    def format_details(self) -> str:
        perf = self.performance
        lines: list[str] = []
        lines.append("[Details]")
        col_cat = 18
        col_name = 28
        header = f"  {'Category':<{col_cat}} {'Recommendation':<{col_name}} Specs / rationale"
        lines.append(header)
        lines.append("  " + "-" * (len(header) - 2))
        for c in self.components:
            first = f"  {c.category:<{col_cat}} {c.name:<{col_name}} {c.specs}"
            lines.append(first)
            if c.rationale:
                lines.append(f"  {'':<{col_cat}} {'':<{col_name}} -> {c.rationale}")
        if perf is not None:
            lines.append("")
            lines.append(f"  No-load RPM              : {perf.no_load_rpm:.0f} RPM")
            lines.append(f"  Loaded RPM (estimate)    : {perf.loaded_rpm:.0f} RPM")
            lines.append(f"  Max thrust (estimate)    : {perf.max_thrust_g:.1f} g")
            lines.append(f"  Battery nominal voltage  : {perf.battery_voltage_nominal_v:.1f} V")
            lines.append(f"  Hover electrical power   : {perf.hover_power_w:.1f} W")
            lines.append(f"  Average mission power    : {perf.average_power_w:.1f} W")
            lines.append(
                f"  Prop tip speed           : {perf.prop_tip_speed_mps:.1f} m/s ({perf.prop_tip_speed_mach:.3f} Mach)"
            )
        return "\n".join(lines)

    def _warnings_and_notes_lines(self) -> list[str]:
        lines: list[str] = []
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
        return lines

    def format_main_report(self) -> str:
        lines = self._report_header_lines() + self._quick_table_lines() + self._performance_lines() + self._warnings_and_notes_lines()
        return "\n".join(lines)

    def format_report(self) -> str:
        # Full report preserves section order and content: main + details + warnings/notes.
        lines = (
            self._report_header_lines()
            + self._quick_table_lines()
            + self._performance_lines()
            + self.format_details().splitlines()
            + [""]
            + self._warnings_and_notes_lines()
        )
        return "\n".join(lines)
