"""Reproduce the HEV / BEV scenario comparison. Currency: CNY; distance: km.

These are user-defined and explicitly assumed scenario parameters, not quotes
for particular vehicles. Costs exclude resale and unscheduled major repairs
unless they are supplied. Tire costs are a smooth replacement approximation.
"""
from dataclasses import dataclass, replace
import json
from pathlib import Path


@dataclass(frozen=True)
class Parameters:
    purchase_h: float = 175000.0
    purchase_e: float = 250000.0
    fuel_l_per_100km: float = 4.5
    energy_kwh_per_100km: float = 20.0
    gasoline: float = 8.0
    charging_efficiency: float = 0.9
    insurance_h: float = 4500.0
    insurance_e: float = 6000.0
    annual_tax_h: float = 420.0
    annual_tax_e: float = 0.0
    oil_service_cost: float = 600.0
    oil_service_km: float = 10000.0
    other_service_cost: float = 300.0
    other_service_km: float = 20000.0
    engine_other_per_km: float = 0.005
    tire_set_h: float = 2400.0
    tire_set_e: float = 3600.0
    tire_life_km_h: float = 60000.0
    tire_life_km_e: float = 50000.0
    tire_life_years: float = 6.0
    suspension_h_per_km: float = 0.01
    suspension_e_per_km: float = 0.01
    other_common_per_year: float = 0.0
    charger_extra: float = 0.0
    repair_extra_h: float = 0.0
    repair_extra_e: float = 0.0
    resale_h: float = 0.0
    resale_e: float = 0.0


DEFAULT = Parameters()


def tire_replacement_cost(km_per_year, years, set_cost, life_km, life_years):
    """Exclude original set included in purchase; smooth remaining set count.

    The difference from integer replacements is less than one set per car.
    Six calendar years is a budgeting assumption, not a replacement directive.
    """
    consumed_sets = max(km_per_year * years / life_km, years / life_years)
    return set_cost * max(consumed_sets - 1.0, 0.0)


def breakdown(km_per_year, years=10, electricity=0.6, params=DEFAULT):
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


def totals(km_per_year, years=10, electricity=0.6, params=DEFAULT):
    h, e = breakdown(km_per_year, years, electricity, params)
    return sum(h.values()), sum(e.values())


def difference(km_per_year, years=10, electricity=0.6, params=DEFAULT):
    h, e = totals(km_per_year, years, electricity, params)
    return e - h


def threshold(years=10, electricity=0.6, params=DEFAULT, target_difference=0):
    """Find first downward crossing of EV minus HEV cost (km/year).

    None means no downward crossing in this model, not missing input.
    The very high search bound is mathematical only, not a feasible usage claim.
    """
    a, b = 0.0, 2_000_000.0
    fa = difference(a, years, electricity, params) - target_difference
    fb = difference(b, years, electricity, params) - target_difference
    if fa <= 0:
        return 0.0
    if fb >= 0:
        return None
    for _ in range(70):
        m = (a + b) / 2
        fm = difference(m, years, electricity, params) - target_difference
        if fm > 0:
            a = m
        else:
            b = m
    return (a + b) / 2


def results():
    curves = []
    for n in range(0, 80001, 250):
        values = {str(e): totals(n, 10, e)[1] for e in (0.35, 0.6, 0.8, 1.2, 1.8)}
        curves.append({"annual_km": n, "hev": totals(n)[0], "bev": values})
    return {
        "date": "2026-11-30", "time_zone": "Asia/Shanghai",
        "parameters": DEFAULT.__dict__,
        "thresholds": [
            {"years": t, "electricity": e, "annual_km": threshold(t, e),
             "near_min": threshold(t, e, target_difference=10000),
             "near_max": threshold(t, e, target_difference=-10000)}
            for t in (5, 8, 10, 15) for e in (0.35, 0.6, 0.8, 1.2, 1.8)
        ],
        "curves_10_years": curves,
    }


if __name__ == "__main__":
    print("10 years, gasoline CNY 8/L, charging efficiency 90%")
    for e in (0.35, 0.6, 0.8, 1.2, 1.8):
        n = threshold(10, e)
        print(f"electricity={e:.2f}: annual_km={n}, total_km={None if n is None else 10*n}")
    print("20,000 km/year:", {e: totals(20000, 10, e) for e in (0.6, 1.2, 1.8)})
    path = Path(__file__).with_name("vehicle-cost-data.json")
    path.write_text(json.dumps(results(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {path.name}")
