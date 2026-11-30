"""Reproduce the HEV / BEV scenario comparison. Currency: CNY; distance: km.

These are user-defined and explicitly assumed scenario parameters, not quotes
for particular vehicles. Costs exclude resale and unscheduled major repairs
unless they are supplied. Tire costs are a smooth replacement approximation.
"""
from dataclasses import dataclass
from math import fsum, isclose
import json
from pathlib import Path


_CONFIG = json.loads(Path(__file__).with_name("defaults.json").read_text(encoding="utf-8"))
DEFAULT_SCENARIO = _CONFIG["scenario"]
_DEFAULT_PARAMETERS = _CONFIG["parameters"]
EXTRAPOLATION_KM = 400_000


@dataclass(frozen=True)
class Parameters:
    purchase_h: float = _DEFAULT_PARAMETERS["purchase_h"]
    purchase_e: float = _DEFAULT_PARAMETERS["purchase_e"]
    fuel_l_per_100km: float = _DEFAULT_PARAMETERS["fuel_l_per_100km"]
    energy_kwh_per_100km: float = _DEFAULT_PARAMETERS["energy_kwh_per_100km"]
    gasoline: float = _DEFAULT_PARAMETERS["gasoline"]
    charging_efficiency: float = _DEFAULT_PARAMETERS["charging_efficiency"]
    insurance_h: float = _DEFAULT_PARAMETERS["insurance_h"]
    insurance_e: float = _DEFAULT_PARAMETERS["insurance_e"]
    annual_tax_h: float = _DEFAULT_PARAMETERS["annual_tax_h"]
    annual_tax_e: float = _DEFAULT_PARAMETERS["annual_tax_e"]
    oil_service_cost: float = _DEFAULT_PARAMETERS["oil_service_cost"]
    oil_service_km: float = _DEFAULT_PARAMETERS["oil_service_km"]
    other_service_cost: float = _DEFAULT_PARAMETERS["other_service_cost"]
    other_service_km: float = _DEFAULT_PARAMETERS["other_service_km"]
    engine_other_per_km: float = _DEFAULT_PARAMETERS["engine_other_per_km"]
    tire_set_h: float = _DEFAULT_PARAMETERS["tire_set_h"]
    tire_set_e: float = _DEFAULT_PARAMETERS["tire_set_e"]
    tire_life_km_h: float = _DEFAULT_PARAMETERS["tire_life_km_h"]
    tire_life_km_e: float = _DEFAULT_PARAMETERS["tire_life_km_e"]
    tire_life_years: float = _DEFAULT_PARAMETERS["tire_life_years"]
    suspension_h_per_km: float = _DEFAULT_PARAMETERS["suspension_h_per_km"]
    suspension_e_per_km: float = _DEFAULT_PARAMETERS["suspension_e_per_km"]
    other_common_per_year: float = _DEFAULT_PARAMETERS["other_common_per_year"]
    charger_extra: float = _DEFAULT_PARAMETERS["charger_extra"]
    repair_extra_h: float = _DEFAULT_PARAMETERS["repair_extra_h"]
    repair_extra_e: float = _DEFAULT_PARAMETERS["repair_extra_e"]
    resale_h: float = _DEFAULT_PARAMETERS["resale_h"]
    resale_e: float = _DEFAULT_PARAMETERS["resale_e"]


DEFAULT = Parameters()


def tire_replacement_cost(km_per_year, years, set_cost, life_km, life_years):
    """Exclude original set included in purchase; smooth remaining set count.

    The difference from integer replacements is less than one set per car.
    Six calendar years is a budgeting assumption, not a replacement directive.
    """
    consumed_sets = max(km_per_year * years / life_km, years / life_years)
    return set_cost * max(consumed_sets - 1.0, 0.0)


def breakdown(km_per_year, years=DEFAULT_SCENARIO["years"], electricity=DEFAULT_SCENARIO["electricity"], params=DEFAULT):
    if km_per_year < 0 or years <= 0 or electricity < 0:
        raise ValueError("Distance and electricity price must be nonnegative; years positive")
    p = params
    if not 0 < p.charging_efficiency <= 1:
        raise ValueError("Charging efficiency must be in (0, 1]")
    n, t, d = float(km_per_year), float(years), km_per_year * years
    common_service = t * p.other_service_cost * max(1.0, n / p.other_service_km)
    h = {
        "购车": p.purchase_h,
        "能源": d * p.fuel_l_per_100km * p.gasoline / 100,
        "保险": t * p.insurance_h,
        "车船税": t * p.annual_tax_h,
        "机油机滤": t * p.oil_service_cost * max(1.0, n / p.oil_service_km),
        "其他常规保养": common_service,
        "发动机低频保养": d * p.engine_other_per_km,
        "轮胎更换摊销": tire_replacement_cost(n, t, p.tire_set_h, p.tire_life_km_h, p.tire_life_years),
        "悬挂维修准备金": d * p.suspension_h_per_km,
        "其他共同年费": t * p.other_common_per_year,
        "新增充电设施": 0.0,
        "额外大修": p.repair_extra_h,
        "减去残值": -p.resale_h,
    }
    e = {
        "购车": p.purchase_e,
        "能源": d * p.energy_kwh_per_100km / 100 / p.charging_efficiency * electricity,
        "保险": t * p.insurance_e,
        "车船税": t * p.annual_tax_e,
        "机油机滤": 0.0,
        "其他常规保养": common_service,
        "发动机低频保养": 0.0,
        "轮胎更换摊销": tire_replacement_cost(n, t, p.tire_set_e, p.tire_life_km_e, p.tire_life_years),
        "悬挂维修准备金": d * p.suspension_e_per_km,
        "其他共同年费": t * p.other_common_per_year,
        "新增充电设施": p.charger_extra,
        "额外大修": p.repair_extra_e,
        "减去残值": -p.resale_e,
    }
    return h, e


def totals(km_per_year, years=DEFAULT_SCENARIO["years"], electricity=DEFAULT_SCENARIO["electricity"], params=DEFAULT):
    h, e = breakdown(km_per_year, years, electricity, params)
    return sum(h.values()), sum(e.values())


def difference(km_per_year, years=DEFAULT_SCENARIO["years"], electricity=DEFAULT_SCENARIO["electricity"], params=DEFAULT):
    h, e = breakdown(km_per_year, years, electricity, params)
    return fsum(e[item] - h[item] for item in h)


SEARCH_LIMIT = 2_000_000


def mileage_knots(years, params, limit):
    """All slope changes in either cost curve, including common maintenance."""
    p = params
    tire_rate = max(1 / years, 1 / p.tire_life_years)
    return sorted({0.0, limit, *(n for n in (
        p.oil_service_km, p.other_service_km,
        p.tire_life_km_h * tire_rate, p.tire_life_km_e * tire_rate,
    ) if 0 < n < limit)})


def _level_segments(years, electricity, params, target, limit):
    knots = mileage_knots(years, params, limit)
    values = (difference(n, years, electricity, params) - target for n in knots)
    values = [0.0 if isclose(v, 0, abs_tol=1e-8) else v for v in values]
    for a, b, fa, fb in zip(knots, knots[1:], values, values[1:]):
        if fa == fb == 0:
            yield a, b, fa, fb
        elif fa == 0:
            yield a, a, fa, fb
        elif fb == 0:
            yield b, b, fa, fb
        elif (fa < 0) != (fb < 0):
            point = a + (b - a) * (fa / (fa - fb))
            yield point, point, fa, fb


def break_even(years=DEFAULT_SCENARIO["years"], electricity=DEFAULT_SCENARIO["electricity"], params=DEFAULT, limit=SEARCH_LIMIT):
    """Return equal-cost points or closed intervals within 0–limit km/year."""
    matches = []
    for start, end, _, _ in _level_segments(years, electricity, params, 0, limit):
        if matches and matches[-1]["end"] == start:
            matches[-1]["end"] = end
        else:
            matches.append({"start": start, "end": end})
    return matches


def threshold(years=DEFAULT_SCENARIO["years"], electricity=DEFAULT_SCENARIO["electricity"], params=DEFAULT, target_difference=0):
    """Legacy first downward threshold; 0 means target already met at zero."""
    if difference(0, years, electricity, params) <= target_difference:
        return 0.0
    return next((a for a, _, fa, fb in _level_segments(
        years, electricity, params, target_difference, SEARCH_LIMIT
    ) if fa > 0 and fb <= 0), None)
