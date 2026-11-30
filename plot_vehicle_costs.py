"""Plot the HEV/BEV scenario using vehicle_cost_model.py in this directory.

Run: python3 plot_vehicle_costs.py
Requires: numpy, matplotlib, and preferably Noto Sans CJK SC for Chinese text.
The model parameters and calculations remain in vehicle_cost_model.py.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

from vehicle_cost_model import DEFAULT, difference, threshold, totals


OUTPUT = Path(__file__).with_name("vehicle-cost-curves.png")
YEARS = 10
EXTRAPOLATION_ANNUAL_KM = 40000
COLORS = {"hev": "#35414A", 0.6: "#007F85", 1.2: "#315BC7", 1.8: "#BD5B25"}
plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Noto Sans CJK SC", "Noto Sans CJK JP", "DejaVu Sans"],
        "font.size": 12,
        "axes.unicode_minus": False,
        "axes.labelcolor": "#3B4651",
        "xtick.color": "#56616D",
        "ytick.color": "#56616D",
        "savefig.facecolor": "white",
    }
)


def series(xs, electricity, total=True, hev=False):
    if total:
        return np.array(
            [totals(x * 10000, YEARS, electricity)[0 if hev else 1] / 10000 for x in xs]
        )
    return np.array([difference(x * 10000, YEARS, electricity) / 10000 for x in xs])


def draw_split(ax, electricity, total=True, hev=False):
    color = COLORS["hev" if hev else electricity]
    x_solid = np.linspace(0.5, EXTRAPOLATION_ANNUAL_KM / 10000, 281)
    x_dashed = np.linspace(EXTRAPOLATION_ANNUAL_KM / 10000, 8, 321)
    ax.plot(x_solid, series(x_solid, electricity, total, hev), color=color, lw=2.8)
    ax.plot(
        x_dashed,
        series(x_dashed, electricity, total, hev),
        color=color,
        lw=2.8,
        ls=(0, (5, 3)),
    )


def style_axis(ax):
    ax.set_xlim(0.5, 8)
    ax.set_xticks([0.5, 1, 2, 3, 4, 5, 6, 7, 8])
    ax.set_xticklabels(["0.5", "1", "2", "3", "4", "5", "6", "7", "8"])
    ax.axvspan(4, 8, color="#F3F4F6", zorder=0)
    ax.axvline(4, color="#B8BEC7", lw=1, ls=(0, (2, 3)), zorder=1)
    ax.grid(axis="y", color="#DFE3E8", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#CCD2D9")
    ax.tick_params(length=0, pad=8)
    ax.set_xlabel("每年行驶里程（万公里）", labelpad=10)


fig = plt.figure(figsize=(10, 10.33), dpi=150, facecolor="white")
fig.text(0.10, 0.965, "混动与纯电：持有 10 年的成本", fontsize=21, weight="bold", color="#1D2A36")
fig.text(0.10, 0.933, "年里程相同，比较购车与使用支出；价格保持不变", fontsize=12, color="#596672")

handles = [Line2D([0], [0], color=COLORS["hev"], lw=3)]
handles += [Line2D([0], [0], color=COLORS[e], lw=3) for e in (0.6, 1.2, 1.8)]
fig.legend(
    handles,
    ["混动", "纯电 0.6 元/度", "纯电 1.2 元/度", "纯电 1.8 元/度"],
    loc="upper left",
    bbox_to_anchor=(0.093, 0.908),
    ncol=4,
    frameon=False,
    fontsize=10.7,
    handlelength=2.2,
    columnspacing=1.7,
)

ax1 = fig.add_axes([0.10, 0.555, 0.85, 0.270])
style_axis(ax1)
ax1.set_title("累计购车 + 用车支出", loc="left", fontsize=14, weight="bold", pad=13, color="#283642")
ax1.set_ylabel("万元", rotation=0, labelpad=21, ha="right")
ax1.yaxis.set_label_coords(-0.03, 1.015)
ax1.set_ylim(20, 75)
ax1.set_yticks([20, 30, 40, 50, 60, 70])
draw_split(ax1, 0.6, hev=True)
for electricity in (0.6, 1.2, 1.8):
    draw_split(ax1, electricity)
ax1.text(6.0, 73.0, "累计 >40 万公里：数学外推", color="#6C7480", fontsize=10.2, ha="center", va="top")

ax2 = fig.add_axes([0.10, 0.175, 0.85, 0.285])
style_axis(ax2)
ax2.set_title("纯电比混动多花多少", loc="left", fontsize=14, weight="bold", pad=13, color="#283642")
ax2.set_ylabel("万元", rotation=0, labelpad=21, ha="right")
ax2.yaxis.set_label_coords(-0.03, 1.015)
ax2.set_ylim(-13.4, 12)
ax2.set_yticks([-12, -8, -4, 0, 4, 8, 12])
ax2.axhspan(-1, 1, color="#DDE1E7", alpha=0.8, zorder=1)
ax2.axhline(0, color="#818B96", lw=1.1, zorder=2)
for electricity in (0.6, 1.2, 1.8):
    draw_split(ax2, electricity, total=False)

ax2.text(0.68, 10.65, "正值：混动更省", fontsize=11, color="#394550", weight="bold")
ax2.text(0.68, -11.9, "负值：纯电更省", fontsize=11, color="#394550", weight="bold")
ax2.text(0.68, 0.18, "相近带：总差额 ±1 万元", fontsize=9.5, color="#4F5B68", va="bottom")

for electricity, textxy in [(0.6, (2.60, 4.0)), (1.2, (6.62, -4.2))]:
    crossing = threshold(YEARS, electricity) / 10000
    color = COLORS[electricity]
    ax2.scatter([crossing], [0], s=46, facecolors="white", edgecolors=color, linewidths=2, zorder=6)
    ax2.annotate(
        f"{electricity:.1f} 元/度：{crossing:.2f} 万公里/年",
        xy=(crossing, 0),
        xytext=textxy,
        color=color,
        fontsize=10.5,
        weight="bold",
        ha="center",
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": "none", "alpha": 0.96},
        arrowprops={"arrowstyle": "-", "color": color, "lw": 1.3},
        zorder=7,
    )

fig.text(0.10, 0.105, "虚线区仅表示高里程数学外推，40 万公里不是车辆寿命界限。", fontsize=10.3, color="#57636F")
fig.text(
    0.10,
    0.077,
    f"汽油 {DEFAULT.gasoline:g} 元/L · 充电效率 {DEFAULT.charging_efficiency:.0%} · 保险 4,500 / 6,000 元/年",
    fontsize=10.4,
    color="#3F4D59",
)
fig.text(0.10, 0.052, "购车 17.5 / 25 万元（混动 / 纯电）；含保养、轮胎、悬挂储备及车船税。", fontsize=10.4, color="#3F4D59")
fig.text(0.10, 0.027, "不扣残值，未计额外大修。费用为情景预算，非车型报价。  2026-11-30", fontsize=10.4, color="#69737E")

fig.savefig(OUTPUT, dpi=150, facecolor="white")
plt.close(fig)
print(OUTPUT)
