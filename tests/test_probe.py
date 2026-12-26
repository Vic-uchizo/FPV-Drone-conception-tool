"""Cross-consistency probe tests between recommendation components and performance."""

from __future__ import annotations

import pytest

from drone_tool.catalog import SIZE_CATALOG
from drone_tool.models import DroneSize, Goal, MissionRequirements
from drone_tool.recommendations import recommend


@pytest.mark.parametrize("size", list(DroneSize))
def test_component_specs_agree_with_performance(size):
    req = MissionRequirements(size, Goal.FREESTYLE, 5.0, 1.0, 0.0, None)
    rec = recommend(req)
    p = rec.performance
    by_cat = {c.category: c for c in rec.components}

    assert f"{p.battery_voltage_nominal_v:.1f} V" in by_cat["Battery"].specs
    assert f"max {p.battery_max_current_a:.1f} A" in by_cat["Battery"].specs
    assert SIZE_CATALOG[size]["motor_stator"] in by_cat["Motors"].specs
    assert f"~{p.wot_current_per_motor_a:.1f} A/motor" in by_cat["ESC"].rationale
    assert f"{p.thrust_to_weight:.2f}" in rec.summary
    assert f"{p.estimated_flight_time_min:.2f} min" in rec.summary
    assert f"{p.estimated_range_km:.2f} km" in rec.summary


@pytest.mark.parametrize("size,goal", [(s, g) for s in DroneSize for g in Goal])
def test_summary_and_report_are_nonempty_and_consistent(size, goal):
    rec = recommend(MissionRequirements(size, goal, 5.0, 1.0, 0.0, None))
    report = rec.format_report()
    for line in rec.summary.split():
        assert line
    assert rec.summary in report
    assert f"Verdict: {rec.verdict}" in report
