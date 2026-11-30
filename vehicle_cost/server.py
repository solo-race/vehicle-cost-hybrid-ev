"""Serve the offline comparator: python -m vehicle_cost.server."""
import argparse
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from math import isfinite
from pathlib import Path

from .model import (
    DEFAULT, DEFAULT_SCENARIO, EXTRAPOLATION_KM, SEARCH_LIMIT, Parameters,
    break_even, breakdown, difference, mileage_knots, totals,
)


WEB = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
DEFAULTS = {"scenario": DEFAULT_SCENARIO, "parameters": asdict(DEFAULT)}
POSITIVE = {
    "years", "charging_efficiency", "oil_service_km", "other_service_km",
    "tire_life_km_h", "tire_life_km_e", "tire_life_years",
}


def _read_inputs(payload, group):
    supplied = payload.get(group, {})
    if not isinstance(supplied, dict):
        raise ValueError(f"{group} must be an object.")
    unknown = supplied.keys() - DEFAULTS[group].keys()
    if unknown:
        raise ValueError(f"Unknown input: {', '.join(sorted(unknown))}.")
    values = DEFAULTS[group] | supplied
    for key, value in values.items():
        if type(value) not in (int, float) or not isfinite(value) or value < 0:
            raise ValueError(f"{key} must be a finite nonnegative number.")
        if key in POSITIVE and value == 0:
            raise ValueError(f"{key} must be greater than zero.")
        if key == "charging_efficiency" and value > 1:
            raise ValueError("charging_efficiency must not exceed 1.")
    return values


def compare(payload):
    """Calculate a scenario from defaults and any supplied input overrides."""
    if not isinstance(payload, dict) or payload.keys() - DEFAULTS.keys():
        raise ValueError("Supply a JSON object with scenario and/or parameters.")
    scenario = _read_inputs(payload, "scenario")
    p = Parameters(**_read_inputs(payload, "parameters"))
    n, years, electricity = (scenario[k] for k in ("km_per_year", "years", "electricity"))
    h, e = breakdown(n, years, electricity, p)
    chart_limit = max(80_000, n * 1.25)
    search_limit = max(SEARCH_LIMIT, chart_limit)
    extrapolation_start = EXTRAPOLATION_KM / years
    matches = break_even(years, electricity, p, search_limit)
    chart_km = set(mileage_knots(years, p, chart_limit)) | {float(n)}
    if extrapolation_start < chart_limit:
        chart_km.add(extrapolation_start)
    for match in matches:
        chart_km.update(x for x in match.values() if x < chart_limit)
    return {
        "scenario": scenario,
        "cumulative_km": n * years,
        "extrapolation_km": EXTRAPOLATION_KM,
        "totals": {"hev": sum(h.values()), "bev": sum(e.values())},
        "difference": difference(n, years, electricity, p),
        "breakdown": [{"item": item, "hev": h[item], "bev": e[item]} for item in h],
        "break_even": matches,
        "search_limit": search_limit,
        "chart": {
            "limit": chart_limit,
            "extrapolation_start": extrapolation_start,
            "points": [dict(zip(("km", "hev", "bev"), (km, *totals(km, years, electricity, p))))
                       for km in sorted(chart_km)],
        },
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, payload):
        self._send(status, json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):
        if self.path == "/api/defaults":
            self._json(HTTPStatus.OK, DEFAULTS)
        elif self.path in STATIC:
            filename, content_type = STATIC[self.path]
            self._send(HTTPStatus.OK, (WEB / filename).read_bytes(), content_type)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if self.path != "/api/compare":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self._json(HTTPStatus.OK, compare(json.loads(body)))
        except (ValueError, OverflowError, ZeroDivisionError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Vehicle cost comparator: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
