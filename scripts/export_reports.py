"""Export an HEV/BEV scenario as JSON, Markdown and SVG."""

import argparse
import json
from pathlib import Path

from vehicle_cost.server import DEFAULTS, compare


REPORTS = Path(__file__).resolve().parents[1] / "reports"
CURVES = "vehicle-cost-curves.svg"


def markdown(result, history):
    scenario = result["scenario"]
    total = result["totals"]
    diff = result["difference"]
    distance = result["cumulative_km"]
    extrapolation = result["extrapolation_km"]
    outcome = (f"混动节省 {diff:,.2f} 元。" if diff > 0
               else f"纯电节省 {-diff:,.2f} 元。" if diff < 0 else "两车总支出相同。")
    lines = [
        "# 混动与纯电长期用车成本",
        "",
        f"持有 {scenario['years']:g} 年，年行驶 {scenario['km_per_year']:,} km，"
        f"累计 {distance:,.0f} km；结算电价 {scenario['electricity']:g} 元/kWh。",
        "",
        f"纯电减混动：{diff:,.2f} 元。{outcome}",
        "",
        "| 费用（元） | 混动 HEV | 纯电 BEV |",
        "| --- | ---: | ---: |",
    ]
    for row in result["breakdown"]:
        lines.append(f"| {row['item']} | {row['hev']:,.2f} | {row['bev']:,.2f} |")
    lines.extend([
        f"| **总计** | **{total['hev']:,.2f}** | **{total['bev']:,.2f}** |",
        "",
        f"![总成本随年里程变化]({CURVES})",
        "",
        "## 总成本相等的年里程",
        "",
        f"搜索范围：0–{result['search_limit']:,.0f} km/年。",
        "",
    ])
    if not result["break_even"]:
        lines.append("在搜索范围内未找到等成本年里程。")
    for match in result["break_even"]:
        start, end = match["start"], match["end"]
        label = f"{start:,.1f}" if start == end else f"{start:,.1f}–{end:,.1f}"
        if end * scenario["years"] > extrapolation:
            label += " km/年（含外推）" if start * scenario["years"] <= extrapolation else " km/年（外推）"
        else:
            label += " km/年"
        lines.append(f"- {label}")
    lines.extend([
        "",
        "## 假设与范围",
        "",
        f"- 累计超过 {extrapolation:,.0f} km 的结果属于数学外推，并非车辆寿命上限。"
        + (" 当前情景已超过此范围。" if distance > extrapolation else ""),
        "- 当输入为车端电耗时，用充电效率折算结算电量；如果输入已是结算电耗，则将充电效率设为 1。",
        "- 轮胎更换使用连续摊销，排除已包含在购车款中的原厂轮胎。仅在输入中指定时扣除残值或计入额外大修费用。",
        "- 所有金额均为情景预算，不是具体车型报价或预测；未计折现。",
        "- [完整情景输入与计算数据](vehicle-cost-data.json)。",
    ])
    if history:
        lines.append("- [v1.0 历史报告与来源](v1.0/vehicle-cost-report.md)（仅供参考，非当前情景）。")
    return "\n".join(lines) + "\n"


def svg(result):
    chart = result["chart"]
    points = chart["points"]
    left, right, top, bottom = 102, 824, 48, 320
    low = min(p[vehicle] for p in points for vehicle in ("hev", "bev"))
    high = max(p[vehicle] for p in points for vehicle in ("hev", "bev"))
    padding = max((high - low) * 0.06, 1.0)
    low, high = low - padding, high + padding

    def x(km):
        return left + (right - left) * km / chart["limit"]

    def y(cost):
        return bottom - (bottom - top) * (cost - low) / (high - low)

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 380" role="img" aria-labelledby="title">',
        '<title id="title">混动与纯电：总成本（元）与年里程（km）</title>',
        '<rect width="860" height="380" fill="#fff"/>',
        '<g font-family="sans-serif" font-size="12" fill="#263443">',
        '<text x="20" y="28">总成本（元）</text>',
        '<text x="824" y="366" text-anchor="end">年里程（km）</text>',
        '<text x="360" y="28" fill="#92400e">混动 HEV</text>',
        '<text x="460" y="28" fill="#075985">纯电 BEV</text>',
    ]
    if chart["extrapolation_start"] < chart["limit"]:
        start = x(chart["extrapolation_start"])
        lines.extend([
            f'<rect x="{start:.2f}" y="{top}" width="{right - start:.2f}" '
            f'height="{bottom - top}" fill="#fef3c7"/>',
            '<text x="824" y="28" text-anchor="end">浅黄色区域：外推</text>',
        ])
    for i in range(5):
        cost = low + (high - low) * i / 4
        km = chart["limit"] * i / 4
        lines.extend([
            f'<path d="M{left} {y(cost):.2f}H{right}" stroke="#d1d5db"/>',
            f'<text x="{left - 9}" y="{y(cost) + 4:.2f}" text-anchor="end">{cost:,.0f}</text>',
            f'<text x="{x(km):.2f}" y="342" text-anchor="middle">{km:,.0f}</text>',
        ])
    current_x = x(result["scenario"]["km_per_year"])
    lines.append(f'<path d="M{current_x:.2f} {top}V{bottom}" stroke="#64748b" stroke-dasharray="4 4"/>')
    for vehicle, color in (("hev", "#92400e"), ("bev", "#075985")):
        vertices = " ".join(f"{x(p['km']):.2f},{y(p[vehicle]):.2f}" for p in points)
        lines.extend([
            f'<polyline points="{vertices}" fill="none" stroke="{color}" stroke-width="3"/>',
            f'<circle cx="{current_x:.2f}" cy="{y(result["totals"][vehicle]):.2f}" r="4" fill="{color}"/>',
        ])
    lines.append("</g></svg>")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="JSON file with scenario/parameters overrides")
    parser.add_argument("--output", type=Path, default=REPORTS, help="output directory (default: reports/)")
    args = parser.parse_args()
    try:
        inputs = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
        result = compare(inputs)
    except (OSError, ValueError, OverflowError, ZeroDivisionError) as exc:
        parser.error(str(exc))
    result["parameters"] = DEFAULTS["parameters"] | inputs.get("parameters", {})
    args.output.mkdir(parents=True, exist_ok=True)
    files = {
        "vehicle-cost-data.json": json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        "vehicle-cost-report.md": markdown(result, (args.output / "v1.0/vehicle-cost-report.md").is_file()),
        CURVES: svg(result),
    }
    for name, content in files.items():
        (args.output / name).write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()
