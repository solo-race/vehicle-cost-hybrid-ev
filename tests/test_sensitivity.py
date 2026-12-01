"""Cross-check the offline report against independent per-car budget arithmetic."""

import json
import re
import unittest
from itertools import product
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from scripts.check_sensitivity import DEFAULTS, baseline_cases, reference_totals


REPORTS = Path(__file__).resolve().parents[1] / "reports"
HTML = "vehicle-cost-sensitivity.html"
JSON = "vehicle-cost-sensitivity-data.json"
PARAMS = DEFAULTS["parameters"]
ZERO = 1e-8


def reference_knots(years, limit):
    p = PARAMS
    switches = [p["oil_service_km"], p["other_service_km"]]
    for car in ("h", "e"):
        life = p[f"tire_life_km_{car}"]
        switches.append(max(life / p["tire_life_years"], life / years))
    return sorted({0, limit, *(n for n in switches if 0 < n < limit)})


def reference_ties(knots, delta):
    """Locate zeros of the piecewise-affine independent cost difference."""
    values = [v if abs(v) > ZERO else 0 for v in map(delta, knots)]
    ties = [(km, km) for km, value in zip(knots, values) if not value]
    for a, b, fa, fb in zip(knots, knots[1:], values, values[1:]):
        if fa == fb == 0:
            ties.append((a, b))
        elif fa * fb < 0:
            point = (a * fb - b * fa) / (fb - fa)
            ties.append((point, point))
    merged = []
    for start, end in sorted(ties):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


class SensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((REPORTS / JSON).read_text(encoding="utf-8"))

    def assertTies(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for item, (start, end) in zip(actual, expected):
            self.assertAlmostEqual(item["start"], start, delta=1e-5)
            self.assertAlmostEqual(item["end"], end, delta=1e-5)

    def test_offline_artifacts_match_and_regenerate(self):
        from scripts.export_sensitivity import main

        html = (REPORTS / HTML).read_text(encoding="utf-8")
        embedded = re.search(r'<script type="application/json" id="sensitivity-data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(embedded)
        summary = {k: v for k, v in self.data["joint"].items() if k != "rows"}
        self.assertEqual(json.loads(embedded[1]), {**self.data, "joint": summary})
        with TemporaryDirectory() as output:
            main(["--output", output])
            for name in (HTML, JSON):
                self.assertTrue(
                    (Path(output) / name).read_text(encoding="utf-8") == (REPORTS / name).read_text(encoding="utf-8"),
                    f"{name} is stale: python -m scripts.export_sensitivity",
                )

    def test_original_baseline_matches_independent_recalculation(self):
        baseline = self.data["baseline"]
        self.assertEqual(self.data["years"], 10)
        self.assertEqual(baseline["km_per_year"], 20_000)
        self.assertEqual(baseline["gasoline"], 8)
        expected = list(baseline_cases())
        self.assertEqual(len(baseline["cases"]), len(expected))
        for case, (electricity, hev, bev, root) in zip(baseline["cases"], expected):
            self.assertEqual(case["electricity"], electricity)
            self.assertAlmostEqual(case["hev"], hev, delta=1e-7)
            self.assertAlmostEqual(case["bev"], bev, delta=1e-7)
            self.assertTies(case["equal"], [] if root is None else [(root, root)])

    def test_offline_model_basis_matches_independent_budgets(self):
        years, basis = self.data["years"], self.data["basis"]
        self.assertEqual(basis["purchase_h"], PARAMS["purchase_h"])
        self.assertEqual(basis["search_limit"], 2_000_000)
        self.assertEqual(self.data["mileage_limit"], 80_000)
        self.assertEqual(self.data["flip_limit"] * years, self.data["extrapolation_km"])
        knots = reference_knots(years, basis["search_limit"])
        self.assertEqual(len(basis["knots"]), len(knots))
        bare = dict(PARAMS, purchase_h=0, purchase_e=0, resale_h=0, resale_e=0, gasoline=0)
        for node, km in zip(basis["knots"], knots):
            self.assertAlmostEqual(node["km"], km, delta=1e-7)
            for actual, expected in zip(node["base"], reference_totals(km, 0, bare, years)):
                self.assertAlmostEqual(actual, expected, delta=1e-7)
            self.assertAlmostEqual(node["fuel"], km * years / 100)
            self.assertAlmostEqual(node["energy"], km * years / 100)

    def test_every_factorial_row_matches_independent_cost_and_sign_changes(self):
        d, joint = self.data, self.data["joint"]
        years, initial = d["years"], d["initial"]
        levels = {**d["assumptions"], "resale": range(len(d["assumptions"]["resale"]))}
        rows = joint["rows"]
        self.assertEqual(joint["case_count"], 1_620)
        self.assertEqual(len(rows), joint["case_count"])
        self.assertCountEqual([tuple(row[key] for key in levels) for row in rows], product(*levels.values()))
        knots = reference_knots(years, d["basis"]["search_limit"])
        flip_knots = reference_knots(years, d["flip_limit"])
        flips = 0
        for index, row in enumerate(rows):
            with self.subTest(index=index):
                resale = d["assumptions"]["resale"][row["resale"]]
                params = dict(
                    PARAMS, purchase_e=PARAMS["purchase_h"] + row["purchase_gap"],
                    resale_h=resale["resale_h"], resale_e=resale["resale_e"],
                    gasoline=row["gasoline"], fuel_l_per_100km=row["fuel"],
                    energy_kwh_per_100km=row["energy"], charging_efficiency=initial["efficiency"],
                )
                electricity = initial["public_price"] + row["share"] * (initial["home_price"] - initial["public_price"])

                def delta(km):
                    hev, bev = reference_totals(km, electricity, params, years)
                    return bev - hev

                self.assertAlmostEqual(row["delta_at_benchmark"], delta(joint["benchmark_mileage"]), delta=1e-7)
                self.assertTies(row["equal"], reference_ties(knots, delta))
                # A strictly negative value at 40,000 also implies one just below it.
                flip = min(map(delta, flip_knots)) < -ZERO
                self.assertEqual(row["bev_below_40k"], flip)
                flips += flip
        self.assertEqual(joint["bev_below_40k_count"], flips)

    def test_factor_ranks_match_analytic_budget_swings(self):
        d, joint = self.data, self.data["joint"]
        levels, initial = d["assumptions"], d["initial"]
        self.assertEqual(joint["benchmark_mileage"], 35_000)
        distance = joint["benchmark_mileage"] * d["years"] / 100
        tariff_gap = initial["home_price"] - initial["public_price"]
        mean_tariff = initial["public_price"] + mean(levels["share"]) * tariff_gap

        def span(values):
            return max(values) - min(values)

        # The editable costs are affine in each factor, so the average
        # paired max-min swing uses the mean level of each coupled factor.
        swings = {
            "share": distance * abs(tariff_gap) * span(levels["share"]) * mean(levels["energy"]) / initial["efficiency"],
            "purchase_gap": span(levels["purchase_gap"]),
            "resale": span([r["resale_h"] - r["resale_e"] for r in levels["resale"]]),
            "gasoline": distance * span(levels["gasoline"]) * mean(levels["fuel"]),
            "fuel": distance * span(levels["fuel"]) * mean(levels["gasoline"]),
            "energy": distance * mean_tariff * span(levels["energy"]) / initial["efficiency"],
        }
        ranking = joint["ranking"]
        self.assertEqual([r["key"] for r in ranking], sorted(swings, key=swings.get, reverse=True))
        self.assertEqual([r["key"] for r in ranking[:2]], ["share", "purchase_gap"])
        for row in ranking:
            self.assertAlmostEqual(row["swing"], swings[row["key"]], delta=1e-7)
