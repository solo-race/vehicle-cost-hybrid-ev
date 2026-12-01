"""Independent arithmetic for auditing the sensitivity export (no model import)."""

import json
from pathlib import Path


DEFAULTS = json.loads(
    (Path(__file__).resolve().parents[1] / "vehicle_cost" / "defaults.json").read_text(encoding="utf-8")
)


def reference_totals(n, electricity, p, years=10):
    """Sum acquisition/disposal, time-based, and distance-based budgets separately."""
    distance = years * n
    shared = years * p["other_common_per_year"] + p["other_service_cost"] * max(
        years, distance / p["other_service_km"]
    )

    def tires(vehicle):
        life = p[f"tire_life_km_{vehicle}"]
        # Convert the calendar replacement rate to equivalent mileage and
        # deduct the first set, paid for as part of the car.
        excess = max(distance, life * years / p["tire_life_years"]) - life
        return max(excess, 0) * p[f"tire_set_{vehicle}"] / life

    fuel_liters = distance / 100 * p["fuel_l_per_100km"]
    billed_kwh = distance / 100 * p["energy_kwh_per_100km"] / p["charging_efficiency"]
    hev = (
        p["purchase_h"] - p["resale_h"] + p["repair_extra_h"]
        + years * (p["insurance_h"] + p["annual_tax_h"])
        + p["oil_service_cost"] * max(years, distance / p["oil_service_km"])
        + distance * (p["engine_other_per_km"] + p["suspension_h_per_km"])
        + fuel_liters * p["gasoline"] + tires("h") + shared
    )
    bev = (
        p["purchase_e"] - p["resale_e"] + p["repair_extra_e"] + p["charger_extra"]
        + years * (p["insurance_e"] + p["annual_tax_e"])
        + distance * p["suspension_e_per_km"]
        + billed_kwh * electricity + tires("e") + shared
    )
    return hev, bev


def baseline_cases():
    """Solve the high-mileage affine tails of the three original 10-year cases."""
    p = DEFAULTS["parameters"]
    years = DEFAULTS["scenario"]["years"]
    n = DEFAULTS["scenario"]["km_per_year"]
    # Below the tail, each cost is affine between these service/tire transitions.
    knots = [
        0, p["oil_service_km"], p["other_service_km"],
        max(p["tire_life_km_h"] / years, p["tire_life_km_h"] / p["tire_life_years"]),
        max(p["tire_life_km_e"] / years, p["tire_life_km_e"] / p["tire_life_years"]),
    ]
    tail = max(knots)
    for electricity in (DEFAULTS["scenario"]["electricity"], 1.2, 1.8):
        def delta(mileage):
            hev, bev = reference_totals(mileage, electricity, p, years)
            return bev - hev

        if min(map(delta, knots)) <= 0:
            raise AssertionError("Expected HEV to be cheaper before the original tail")
        gap = delta(tail)
        slope = (delta(tail + 10_000) - gap) / 10_000
        root = tail - gap / slope if slope < 0 else None
        yield electricity, *reference_totals(n, electricity, p, years), root


if __name__ == "__main__":
    print("Independent 10-year baseline; totals at 20,000 km/year:")
    for electricity, hev, bev, root in baseline_cases():
        tie = "none" if root is None else f"{root:,.2f} km/year"
        print(f"{electricity:.2f} CNY/kWh: HEV {hev:,.2f}, BEV {bev:,.2f}; equal cost: {tie}")
