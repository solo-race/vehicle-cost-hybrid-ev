"""Export the ten-year HEV/BEV sensitivity analysis as offline HTML and JSON."""

import argparse
import json
from collections import defaultdict
from dataclasses import replace
from itertools import product
from pathlib import Path
from statistics import fmean

from vehicle_cost import model


REPORTS = Path(__file__).resolve().parents[1] / "reports"
TEMPLATE = Path(__file__).with_name("sensitivity_page.html")
YEARS = 10
MILEAGE_LIMIT = 80_000
FLIP_LIMIT = 40_000
BENCHMARK_MILEAGE = 35_000
PUBLIC_PRICE = 1.8
ZERO_COST = 1e-8


def _baseline():
    n = model.DEFAULT_SCENARIO["km_per_year"]
    cases = []
    for electricity in (model.DEFAULT_SCENARIO["electricity"], 1.2, PUBLIC_PRICE):
        hev, bev = model.totals(n, YEARS, electricity)
        cases.append({
            "electricity": electricity, "hev": hev, "bev": bev,
            "equal": model.break_even(YEARS, electricity),
        })
    return {"km_per_year": n, "gasoline": model.DEFAULT.gasoline, "cases": cases}


def _basis():
    """Tabulate the model's affine pieces, with the editable terms separated."""
    no_energy_or_capital = replace(
        model.DEFAULT, gasoline=0, purchase_h=0, purchase_e=0, resale_h=0, resale_e=0,
    )
    unit_energy = replace(
        model.DEFAULT, gasoline=1, fuel_l_per_100km=1, energy_kwh_per_100km=1,
        charging_efficiency=1,
    )
    knots = []
    for km in model.mileage_knots(YEARS, model.DEFAULT, model.SEARCH_LIMIT):
        h, e = model.breakdown(km, YEARS, 1, unit_energy)
        knots.append({
            "km": km, "base": list(model.totals(km, YEARS, 0, no_energy_or_capital)),
            "fuel": h["能源"], "energy": e["能源"],
        })
    return {"search_limit": model.SEARCH_LIMIT, "purchase_h": model.DEFAULT.purchase_h, "knots": knots}


def _rank(rows, factors):
    ranking = []
    for key in factors:
        paired = defaultdict(list)
        for row in rows:
            peers = tuple(row[other] for other in factors if other != key)
            paired[peers].append(row["delta_at_benchmark"])
        ranking.append({"key": key, "swing": fmean(max(group) - min(group) for group in paired.values())})
    return sorted(ranking, key=lambda entry: -entry["swing"])


def _scan(assumptions, initial):
    levels = {**assumptions, "resale": range(len(assumptions["resale"]))}
    within_flip = model.mileage_knots(YEARS, model.DEFAULT, FLIP_LIMIT)
    rows = []
    for values in product(*levels.values()):
        s = dict(zip(levels, values))
        resale = assumptions["resale"][s["resale"]]
        p = replace(
            model.DEFAULT,
            purchase_e=model.DEFAULT.purchase_h + s["purchase_gap"],
            resale_h=resale["resale_h"], resale_e=resale["resale_e"],
            gasoline=s["gasoline"], fuel_l_per_100km=s["fuel"], energy_kwh_per_100km=s["energy"],
            charging_efficiency=initial["efficiency"],
        )
        electricity = s["share"] * initial["home_price"] + (1 - s["share"]) * initial["public_price"]
        # Between knots the difference is affine. Strict negativity at the
        # upper endpoint also implies negativity just below it by continuity.
        rows.append({
            **s,
            "delta_at_benchmark": model.difference(BENCHMARK_MILEAGE, YEARS, electricity, p),
            "bev_below_40k": any(model.difference(km, YEARS, electricity, p) < -ZERO_COST for km in within_flip),
            "equal": model.break_even(YEARS, electricity, p),
        })
    return {
        "case_count": len(rows),
        "bev_below_40k_count": sum(row["bev_below_40k"] for row in rows),
        "benchmark_mileage": BENCHMARK_MILEAGE,
        "ranking": _rank(rows, levels),
        "rows": rows,
    }


def build_data():
    """Build the full scan and the data needed by the disconnected page."""
    p = model.DEFAULT
    initial = {
        "km": BENCHMARK_MILEAGE, "share": 1, "gasoline": p.gasoline,
        "purchase_gap": p.purchase_e - p.purchase_h, "resale_h": p.resale_h, "resale_e": p.resale_e,
        "fuel": p.fuel_l_per_100km, "energy": p.energy_kwh_per_100km, "efficiency": p.charging_efficiency,
        "home_price": model.DEFAULT_SCENARIO["electricity"], "public_price": PUBLIC_PRICE,
    }
    # Deliberate synthetic scenario levels, not prices or measurements.
    assumptions = {
        "gasoline": [6.5, 8, 9.5],
        "share": [0, 0.25, 0.5, 0.75, 1],
        "purchase_gap": [25_000, 50_000, 75_000, 100_000],
        "resale": [
            {"label": "不计残值（基准）", "resale_h": 0, "resale_e": 0},
            {"label": "HEV 残值高 2.5 万", "resale_h": 45_000, "resale_e": 20_000},
            {"label": "BEV 残值高 2.5 万", "resale_h": 20_000, "resale_e": 45_000},
        ],
        "fuel": [4, 4.5, 5.5],
        "energy": [16, 20, 24],
    }
    return {
        "years": YEARS, "mileage_limit": MILEAGE_LIMIT, "flip_limit": FLIP_LIMIT,
        "extrapolation_km": model.EXTRAPOLATION_KM,
        "baseline": _baseline(), "initial": initial, "assumptions": assumptions,
        "basis": _basis(), "joint": _scan(assumptions, initial),
    }


def render_html(data, template):
    """Embed the model data; only the full factorial rows live in the JSON."""
    marker = "__SENSITIVITY_DATA__"
    if template.count(marker) != 1:
        raise ValueError(f"Page template must contain one {marker} marker")
    joint_summary = {key: value for key, value in data["joint"].items() if key != "rows"}
    embedded = {**data, "joint": joint_summary}
    payload = json.dumps(embedded, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return template.replace(marker, payload.replace("<", "\\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORTS, help="output directory (default: reports/)")
    output = parser.parse_args(argv).output
    try:
        data = build_data()
        html = render_html(data, TEMPLATE.read_text(encoding="utf-8"))
        scenario_json = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        output.mkdir(parents=True, exist_ok=True)
        (output / "vehicle-cost-sensitivity.html").write_text(html, encoding="utf-8")
        (output / "vehicle-cost-sensitivity-data.json").write_text(scenario_json, encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
