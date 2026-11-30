from dataclasses import replace
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
import unittest

from vehicle_cost.model import DEFAULT, break_even, difference, totals
from vehicle_cost.server import Handler


class ModelTests(unittest.TestCase):
    def test_preserved_baseline_and_energy_scenarios(self):
        hev, bev = totals(20_000)
        self.assertAlmostEqual(hev, 319_800)
        self.assertAlmostEqual(bev, 352_466.6666667)
        self.assertAlmostEqual(difference(20_000), bev - hev)
        for electricity, expected in [(0.6, 32_580.23), (1.2, 66_965.70)]:
            with self.subTest(electricity=electricity):
                [match] = break_even(electricity=electricity)
                self.assertEqual(match["start"], match["end"])
                self.assertAlmostEqual(match["start"], expected, places=2)
                self.assertAlmostEqual(difference(match["start"], electricity=electricity), 0)
        self.assertEqual(break_even(electricity=1.8), [])

    def test_equal_cost_can_include_two_points_or_a_flat_interval(self):
        params = replace(
            DEFAULT, purchase_h=0, purchase_e=20, gasoline=0, insurance_h=0, insurance_e=0,
            annual_tax_h=0, annual_tax_e=0, oil_service_cost=10, oil_service_km=10,
            engine_other_per_km=0, tire_set_h=0, tire_set_e=60, tire_life_km_e=30,
        )
        self.assertEqual(break_even(1, 0, params, limit=100), [
            {"start": 20, "end": 20}, {"start": 40, "end": 40},
        ])
        self.assertEqual(break_even(1, 0, replace(params, purchase_e=10), limit=100), [
            {"start": 0, "end": 10}, {"start": 50, "end": 50},
        ])


class LocalServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        thread = Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, payload=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            if payload is None:
                connection.request("GET", path)
            else:
                connection.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
            response = connection.getresponse()
            content_type = response.getheader("Content-Type")
            body = response.read().decode()
            if content_type.startswith("application/json"):
                body = json.loads(body)
            return response.status, content_type, body
        finally:
            connection.close()

    def test_serves_page_and_assets_over_loopback(self):
        for path, kind in [("/", "text/html"), ("/styles.css", "text/css"), ("/app.js", "text/javascript")]:
            with self.subTest(path=path):
                status, content_type, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertTrue(content_type.startswith(kind))
                self.assertTrue(body)
        self.assertEqual(self.request("/api/defaults")[2]["scenario"]["km_per_year"], 20_000)

    def test_purchase_overrides_flow_through_totals_breakdown_and_chart(self):
        baseline = self.request("/api/compare", {})[2]
        prices = {"purchase_h": 180_000, "purchase_e": 210_000}
        status, _, result = self.request("/api/compare", {"parameters": prices})
        self.assertEqual(status, 200)
        self.assertEqual(result["totals"]["hev"], baseline["totals"]["hev"] + 5_000)
        self.assertAlmostEqual(result["totals"]["bev"], baseline["totals"]["bev"] - 40_000)
        self.assertAlmostEqual(result["difference"], baseline["difference"] - 45_000)
        self.assertNotEqual(result["break_even"], baseline["break_even"])
        self.assertEqual(result["breakdown"][0], {"item": "购车", "hev": 180_000, "bev": 210_000})
        selected = next(p for p in result["chart"]["points"] if p["km"] == result["scenario"]["km_per_year"])
        for vehicle in ("hev", "bev"):
            self.assertEqual(result["totals"][vehicle], sum(p[vehicle] for p in result["breakdown"]))
            self.assertEqual(result["totals"][vehicle], selected[vehicle])
        self.assertEqual(self.request("/api/compare", {})[2], baseline)

    def test_rejects_invalid_numeric_inputs(self):
        for parameters in [{"purchase_e": -1}, {"charging_efficiency": 0}, {"purchase_h": "180000"}]:
            with self.subTest(parameters=parameters):
                status, _, body = self.request("/api/compare", {"parameters": parameters})
                self.assertEqual(status, 400)
                self.assertIn("error", body)
