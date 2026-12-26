# Formulas & Calibration — FPV Drone Conception Tool

This document lists **every formula** used by `drone_tool/formulas.py` and the empirical
calibration constants used by the sizing algorithm. All estimates are engineering
approximations intended to compare candidate builds; they are **not** a substitute for
bench testing (thrust stand / flight log).

## 1. Notation & constants

| Symbol | Meaning | Value / unit |
|---|---|---|
| `S` | LiPo cell count ("1S", "2S", …) | integer |
| `U_nom` | nominal LiPo cell voltage | `3.7 V` |
| `U_max` | full-charge LiPo cell voltage | `4.2 V` |
| `Q` | battery capacity | `mAh` |
| `C` | battery discharge rating | `C` |
| `Kv` | motor velocity constant | `RPM / V` |
| `D` | propeller diameter | `in` (1 in = 0.0254 m) |
| `P` | propeller pitch | `in` |
| `n` | number of motors / propellers | `4` |
| `m` | estimated take-off mass | `g` |
| `W` | weight force | `N` |
| `g0` | standard gravity | `9.80665 m/s²` |
| `ρ` | air density at sea level | `1.225 kg/m³` |
| `c` | speed of sound at sea level | `343 m/s` |
| `28.35` | grams per ounce (existing `main.py`) | `28.35 g/oz` |
| `1e-10` | empirical thrust coefficient (existing `main.py`) | — |
| `η_thrust` | real-world thrust adjustment (existing `main.py`) | `0.80` |
| `f_load` | loaded-RPM factor (see §3) | `0.68` |
| `η_hover` | combined small-propeller + motor + ESC efficiency | `0.30` |
| `f_usable` | usable battery fraction (LiPo longevity) | `0.80` |
| `f_reserve` | range safety / return reserve | `0.20` |
| `k_batt` | LiPo mass per mAh per cell | `0.028 g/(mAh·cell)` |

## 2. Battery

**Nominal voltage** — `nominal_voltage(S)`:
```
U_nom_total = 3.7 * S                      [V]
```

**Maximum charge voltage** — `max_charge_voltage(S)`:
```
U_max_total = 4.2 * S                      [V]
```
LiPo storage voltage is ≈ `3.85 * S` (informational only, not used in calculations).

**Maximum continuous battery current** — `max_battery_current(Q, C)` (from existing `main.py`):
```
I_batt_max = (Q / 1000) * C                [A]
```

**Stored energy** — `battery_energy_wh(Q, U)`:
```
E = (Q / 1000) * U                         [Wh]
```

**Estimated battery mass** — `battery_weight_g(Q, S)`:
```
m_batt ≈ 0.028 * Q * S                     [g]
```
Derived from typical LiPo energy density of ~160–180 Wh/kg. Examples: 1S 450 mAh ≈ 13 g,
4S 1300 mAh ≈ 146 g, 6S 1300 mAh ≈ 218 g, 6S 4000 mAh ≈ 672 g.

## 3. Motor speed & propeller thrust

**No-load RPM** — `no_load_rpm(Kv, U)` (from existing `main.py`):
```
RPM_noload = Kv * U                        [RPM]
```

**Estimated RPM under propeller load** — `loaded_rpm(Kv, U, f_load=0.68)`:
```
RPM_loaded = f_load * Kv * U               [RPM]
```
A brushless motor never reaches its no-load RPM when driving a propeller. `f_load = 0.68`
is an empirical average across FPV prop/motor classes; it replaces the unmodelled loss that
caused the original `Kv * U` estimate to over-predict thrust on larger props. The original
no-load formula is kept as an explicit function for reference.

**Theoretical static thrust** — `theoretical_thrust_grams(D, P, RPM, n=4)`
(existing `main.py` formula, dimensionless `rpm` argument):
```
T_theo = n * 28.35 * P * D³ * RPM² * 1e-10 [g]
```
Origin: empirical propeller relation `T [oz] ≈ 1e-10 · P · D³ · RPM²` with `D, P` in inches,
converted from ounces to grams with `28.35 g/oz`.

**Adjusted (estimated) static thrust** — `adjusted_thrust_grams(D, P, RPM, n=4, η_thrust=0.8)`
(existing `main.py`):
```
T_est = η_thrust * T_theo                  [g]
```
When sizing, `RPM = RPM_loaded`, i.e. `T_est = 0.8 · n · 28.35 · P · D³ · (0.68 · Kv · U)² · 1e-10`.
The combined calibration (`0.8 × 0.68² ≈ 0.37` of the original no-load formula) yields
realistic thrust-to-weight ratios across 1S whoops to 10-inch long-range quads.

**Thrust-to-weight ratio** — `thrust_to_weight_ratio(T_est, m)`:
```
TW = T_est / m                             [-]
```
Typical goals: 2–3 for long range / cinematic, 4–6 for freestyle, 6+ for racing.

**Hover throttle fraction** — `hover_throttle_ratio(m, T_est)`:
```
δ_hover = m / T_est                        [-]  (0..1 usable; >1 cannot hover)
```

**Propeller tip speed** — `prop_tip_speed_mps(D, RPM)` and `tip_speed_mach(v)`:
```
v_tip = π · (D · 0.0254) · RPM / 60        [m/s]
M_tip = v_tip / 343                        [-]
```
Props become inefficient and noisy above ≈ `0.85 Mach`; the tool warns above this limit.

## 4. Power, current & endurance

**Total propeller disk area** — `prop_disk_area_m2(D, n=4)`:
```
A = n · π · (D · 0.0254 / 2)²              [m²]
```

**Ideal (momentum-theory) hover power** — `ideal_hover_power_w(m, D, n=4)`:
```
W   = (m / 1000) · g0                      [N]
P_ideal = W^(3/2) / sqrt(2 · ρ · A)        [W]
```
This is the actuator-disk minimum induced power for static hover.

**Electrical hover power** — `hover_electrical_power_w(m, D, n=4, η_hover=0.30)`:
```
P_hover = P_ideal / η_hover                [W]
```
`η_hover = 0.30` combines small-propeller figure of merit (~0.55), motor efficiency (~0.75)
and ESC efficiency (~0.97), i.e. ~0.40 in ideal conditions, derated to 0.30 for small props
operating at low throttle.

**Electrical power at full throttle (WOT)** — `wot_electrical_power_w(T_est, D, n=4, η_hover=0.30)`:
```
P_wot = ((T_est / 1000 · g0)^(3/2) / sqrt(2 · ρ · A)) / η_hover   [W]
```
Applying momentum theory to the *maximum estimated thrust* gives an upper-bound current draw
for selecting the battery C-rating and ESC.

**Current from power** — `current_from_power(P, U)`:
```
I = P / U                                  [A]
```
Total WOT current `I_wot = P_wot / U_nom_total`; per motor `I_motor = I_wot / n`.
These are compared against `I_batt_max` and the ESC continuous rating (selection adds a
`1.25` safety margin for battery C-rating and ESC current).

**Estimated flight time** — `flight_time_min(Q, U, P, f_usable=0.80)`:
```
t = 60 · f_usable · E / P                  [min],  E = (Q / 1000) * U
```
Only 80% of the pack energy is used (LiPo should not be discharged below ~3.5 V/cell).
The `P` passed by the sizing algorithm is `P_hover · k_mission` where `k_mission` is a
mission power factor (1.15 long range, 1.30 cinematic, 1.40 all-round, 1.70 freestyle,
2.20 racing), accounting for maneuvering and average throttle above hover.

**Estimated one-way range** — `range_km(v_cruise, t, f_reserve=0.20)`:
```
R = v_cruise · (t · 60) · (1 - f_reserve) / 1000   [km]
```
20% of the flight time is kept in reserve for return / headwind / landing. Cruise speed is
`catalog.cruise_speed_mps · profile.speed_factor` and ignores wind. VTX power is chosen
from the **target** range (100 mW < 0.5 km, 200 < 1.5, 400 < 3, 600 < 5, 800 < 8,
1000 < 12, else 1600 mW), capped by goal (racing ≤ 200 mW, freestyle ≤ 600 mW,
cinematic ≤ 800 mW). VTX/radio link range depends on antennas and local regulations.

## 5. Iterative battery sizing

Because a bigger battery increases take-off mass (and thus required power) while also
increasing available energy, capacity is solved by fixed-point iteration (4 iterations):

```
Q₀ = catalog base capacity
repeat 4 times:
    m   = m_base + 0.028 · Q · S + m_payload
    P   = P_hover(m, D, n) · k_mission
    t   = flight_time_min(Q, U_nom_total, P)
    Q   = nearest_standard_mah(Q · clamp(t_target / t, 0.5, 2.0))
```
`nearest_standard_mah` snaps to `(450, 650, 850, 1000, 1300, 1500, 1800, 2200, 2600,
3000, 4000, 5000, 6000, 8000, 10000)` and clamps to `[450, 10000]`. C-rating and ESC
rating are then snapped to standard ladders `(60, 80, 100, 120, 150, 180) C` and
`(6, 10, 15, 20, 25, 35, 45, 60, 80, 100, 120) A`.

## 6. Worked example — 5" freestyle (no payload)

Inputs: `INCH_5`, `FREESTYLE`, target 5 min, 1 km, 0 g payload, 6S.
Base (from catalog): `D = 5.0 in`, `P = 4.3 in`, `Kv = 1600`, `m_base = 320 g`,
`Q₀ = 1300 mAh`, `C = 100`, `U_nom = 22.2 V`, `cruise = 15 m/s`.

1. `m = 320 + 0.028·1300·6 ≈ 538 g` → `A = 4·π·(0.127/2)² = 0.0507 m²`,
   `W = 5.28 N`, `P_ideal = 5.28^1.5 / sqrt(2·1.225·0.0507) ≈ 34.4 W`,
   `P_hover = 34.4 / 0.30 ≈ 114.8 W`, `P_avg = 114.8 · 1.70 ≈ 195 W`.
2. `E = 1.3 · 22.2 = 28.9 Wh` → `t = 60 · 0.8 · 28.9 / 195 ≈ 7.1 min`.
   Iterating toward the 5 min target snaps capacity `1300 → 850 → 650 mAh`
   (final `m ≈ 429 g`, `P_hover ≈ 81.7 W`, `P_avg ≈ 138.9 W`, `t ≈ 5.0 min`).
3. `RPM_noload = 1600 · 22.2 = 35 520`, `RPM_loaded = 0.68 · 35 520 = 24 154`.
4. `T_est = 0.8 · 4 · 28.35 · 4.3 · 125 · (24154² · 1e-10) ≈ 2845 g` → `TW ≈ 6.6`,
   `δ_hover ≈ 0.15`, `v_tip ≈ 161 m/s (0.47 Mach)`.
5. `P_wot ≈ 1394 W` → `I_wot ≈ 62.8 A` (≈ 15.7 A/motor) → 6S 650 mAh 120C gives
   `I_batt_max = 78.0 A ≥ 62.8 A`, ESC 35 A ≥ 15.7 A: both sufficient.
   Estimated one-way range at 15 m/s with 20% reserve ≈ 3.6 km.

These numbers match typical 5" 6S builds (≈ 4–7 min, T/W ≈ 5–7, ~16–20 A/motor peak).

## 7. Limitations

- Static thrust, hover power and endurance are empirical/momentum-theory estimates;
  real results depend on prop brand, motor/ESC timing, altitude, temperature, battery
  internal resistance, wind and flying style.
- Air density is fixed at sea level (1.225 kg/m³); high-altitude flying reduces thrust.
- Range is a theoretical cruise estimate; radio/VTX link budget and line-of-sight
  regulations are not modelled. Always respect local VTX power and VLOS rules.
- Component weights are catalog averages; weigh the actual build before maiden flight.
