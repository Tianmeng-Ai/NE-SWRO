#!/usr/bin/env python3
"""Generate figures for the non-gating capacity-mix / capacity-scale sensitivity analysis."""

from __future__ import annotations

import json

import matplotlib.pyplot as plt
import numpy as np

from acceptance.config import PROJECT_ROOT

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 140,
    "savefig.dpi": 220,
    "axes.grid": True,
    "grid.alpha": 0.22,
})

MIX_DIR = PROJECT_ROOT / "results" / "acceptance" / "capacity_mix"
FIG_DIR = PROJECT_ROOT / "figures" / "capacity_mix"
SHORT_LABELS = {
    "mix_pv000": "PV 0%",
    "mix_pv025": "PV 25%",
    "mix_pv040": "PV 40%\n(基线)",
    "mix_pv060": "PV 60%",
    "mix_pv075": "PV 75%",
    "mix_pv100": "PV 100%",
    "scale_1200": "1200 kW",
    "scale_1800": "1800 kW",
}


def _save(fig: plt.Figure, name: str) -> str:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / name
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return str(path.relative_to(PROJECT_ROOT))


def mix_metrics(summary: dict) -> str:
    cases = sorted([c for c in summary["cases"] if c["group"] == "mix"], key=lambda c: c["pv_share"])
    x = [c["pv_share"] * 100 for c in cases]
    grid = [c["metrics"]["grid_energy_share"] * 100 for c in cases]
    util = [c["metrics"]["renewable_utilization"] * 100 for c in cases]
    curt = [c["metrics"]["curtailment_kwh"] / 1000.0 for c in cases]

    fig, ax2 = plt.subplots(figsize=(9.4, 4.8))
    ax2.bar(x, curt, width=5.0, color="#bdc3c7", alpha=0.75, label="年总弃电（右轴）", zorder=1)
    ax2.set_ylabel("年总弃电 / MWh")
    ax2.set_ylim(0, max(curt) * 1.28)
    for xi, ci in zip(x, curt):
        ax2.text(xi, ci * 0.965, f"{ci:.0f}", ha="center", va="top", fontsize=7.6,
                 color="white", fontweight="bold")

    ax1 = ax2.twinx()
    ax1.plot(x, grid, marker="o", lw=1.9, color="#c0392b", label="年备用电网占比（左轴）", zorder=3)
    ax1.plot(x, util, marker="s", lw=1.9, color="#2874a6", label="年新能源利用率（左轴）", zorder=3)
    ax1.axhline(15.0, color="#c0392b", ls="--", lw=1.0, alpha=0.75, label="电网占比 15% 约束", zorder=2)
    ax1.axvline(40.0, color="#7f8c8d", ls=":", lw=1.0, zorder=2)
    ax1.text(41.0, 92, "基线 40:60", fontsize=8.2, color="#566573")
    ax1.set_xlabel("光伏容量占比（总装机 1500 kW 固定）/ %")
    ax1.set_ylabel("比例 / %")
    ax1.set_xlim(-6, 106)
    ax1.set_ylim(0, 100)
    ax1.set_xticks([0, 25, 40, 60, 75, 100])
    for xi, g in zip(x, grid):
        ax1.annotate(f"{g:.1f}", (xi, g), textcoords="offset points", xytext=(0, 7),
                     ha="center", fontsize=8.0, color="#c0392b", fontweight="bold" if xi == 40 else "normal")
    for xi, u in zip(x, util):
        ax1.annotate(f"{u:.1f}", (xi, u), textcoords="offset points", xytext=(0, -13),
                     ha="center", fontsize=8.0, color="#2874a6", fontweight="bold" if xi == 40 else "normal")

    ax2.set_zorder(1)
    ax1.set_zorder(2)
    ax1.patch.set_visible(False)
    handles, labels = [], []
    for axis in (ax1, ax2):
        h, l = axis.get_legend_handles_labels()
        handles.extend(h)
        labels.extend(l)
    ax1.legend(handles, labels, loc="upper left", fontsize=8.0, ncol=2, framealpha=0.92)
    ax1.set_title("新能源容量配比敏感性（年度 8760 h，非门控）", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "fig_capacity_mix_metrics.png")


def mix_seasonal(summary: dict) -> str:
    cases = sorted([c for c in summary["cases"] if c["group"] == "mix"], key=lambda c: c["pv_share"])
    colors = ["#7f8c8d", "#2e86c1", "#c0392b", "#e67e22", "#27ae60", "#8e44ad"]
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.7))
    ax = axes[0]
    for color, case in zip(colors, cases):
        pct = int(round(case["pv_share"] * 100))
        months = [m["month"] for m in case["monthly"]]
        values = [m["grid_share"] * 100 for m in case["monthly"]]
        is_base = case["baseline"]
        ax.plot(months, values, marker="o", ms=3.2, lw=2.4 if is_base else 1.4,
                color=color, alpha=1.0 if is_base else 0.85,
                label=f"PV {pct}%" + ("（基线）" if is_base else ""), zorder=4 if is_base else 2)
    ax.axhline(15.0, color="#c0392b", ls="--", lw=0.9, alpha=0.7)
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("月份")
    ax.set_ylabel("备用电网电量 / RO耗电 / %")
    ax.set_title("(a) 分月备用电网占比", fontsize=11.5)
    ax.set_ylim(0, max(m["grid_share"] * 100 for c in cases for m in c["monthly"]) * 1.1)
    ax.legend(fontsize=7.8, ncol=2, loc="upper left")

    ax = axes[1]
    x = np.arange(len(cases))
    width = 0.26
    series = [
        ("全年", [c["metrics"]["grid_energy_share"] * 100 for c in cases], "#34495e"),
        ("夏季(6-8月)", [c["seasonal"]["summer"]["grid_share"] * 100 for c in cases], "#e67e22"),
        ("冬季(12-2月)", [c["seasonal"]["winter"]["grid_share"] * 100 for c in cases], "#2874a6"),
    ]
    for offset, (label, values, color) in zip((-width, 0.0, width), series):
        bars = ax.bar(x + offset, values, width=width, color=color, label=label)
        for rect, value in zip(bars, values):
            if value < 5.0:
                continue
            ax.text(rect.get_x() + rect.get_width() / 2, value + 1.0, f"{value:.1f}",
                    ha="center", va="bottom", fontsize=6.3, rotation=90, color="#34495e")
    ax.axhline(15.0, color="#c0392b", ls="--", lw=0.9, alpha=0.7)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{int(round(c['pv_share'] * 100))}%" for c in cases])
    ax.set_xlabel("光伏容量占比（总装机 1500 kW）")
    ax.set_ylabel("备用电网占比 / %")
    ax.set_title("(b) 全年与冬夏季节备用电网占比", fontsize=11.5)
    max_bar = max(
        max(c["seasonal"][s]["grid_share"] * 100 for s in ("summer", "winter")) for c in cases
    )
    ax.set_ylim(0, max(max_bar * 1.16, 80))
    ax.legend(fontsize=8.0, loc="upper left")
    fig.suptitle("配比变化下的季节互补性与备用电网需求", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    return _save(fig, "fig_capacity_mix_seasonal.png")


def capacity_scale(summary: dict) -> str:
    cases = [c for c in summary["cases"] if c["group"] == "scale"]
    baseline = next(c for c in summary["cases"] if c["baseline"])
    scale = sorted(cases + [baseline], key=lambda c: c["total_kw"])
    x = [c["total_kw"] for c in scale]
    grid = [c["metrics"]["grid_energy_share"] * 100 for c in scale]
    util = [c["metrics"]["renewable_utilization"] * 100 for c in scale]
    bus = [c["metrics"]["bus_curtailment_kwh"] / 1000 for c in scale]
    export = [c["metrics"]["export_limit_curtailment_kwh"] / 1000 for c in scale]

    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.3))
    ax = axes[0]
    ax.plot(x, grid, marker="o", lw=1.9, color="#c0392b", label="年备用电网占比")
    ax.plot(x, util, marker="s", lw=1.9, color="#2874a6", label="年新能源利用率")
    ax.axhline(15.0, color="#c0392b", ls="--", lw=0.9, alpha=0.7)
    for xi, g, u in zip(x, grid, util):
        ax.annotate(f"{g:.1f}", (xi, g), textcoords="offset points", xytext=(0, 7),
                    ha="center", fontsize=8.2, color="#c0392b")
        ax.annotate(f"{u:.1f}", (xi, u), textcoords="offset points", xytext=(0, -13),
                    ha="center", fontsize=8.2, color="#2874a6")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{int(t)} kW" + ("\n(基线)" if abs(t - baseline["total_kw"]) < 1e-6 else "") for t in x])
    ax.set_xlabel("新能源总装机（PV:Wind = 40:60）")
    ax.set_ylabel("比例 / %")
    ax.set_ylim(0, 100)
    ax.set_title("(a) 总容量规模对年度指标的影响", fontsize=11.5)
    ax.legend(fontsize=8.2, loc="lower left")

    ax = axes[1]
    width = 170
    ax.bar(x, bus, width=width, color="#7f8c8d", label="母线弃电")
    ax.bar(x, export, width=width, bottom=bus, color="#e67e22", label="并网上限弃电")
    for xi, b, e in zip(x, bus, export):
        total = b + e
        ax.text(xi, total + 60, f"{total:.0f}\n(上限 {e:.0f})", ha="center", va="bottom", fontsize=7.6, color="#34495e")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{int(t)} kW" + ("\n(基线)" if abs(t - baseline["total_kw"]) < 1e-6 else "") for t in x])
    ax.set_xlabel("新能源总装机（PV:Wind = 40:60）")
    ax.set_ylabel("年弃电量 / MWh")
    ax.set_ylim(0, max(b + e for b, e in zip(bus, export)) * 1.22)
    ax.set_title("(b) 年弃电量及其构成", fontsize=11.5)
    ax.legend(fontsize=8.2, loc="upper left")
    fig.suptitle("新能源总装机容量对照（固定 40:60 配比）", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    return _save(fig, "fig_capacity_scale.png")


def cross_platform(summary: dict) -> str | None:
    comp_path = MIX_DIR / "capacity_mix_simulink_comparison.json"
    if not comp_path.exists():
        return None
    comp = json.loads(comp_path.read_text(encoding="utf-8"))
    rows = [c for c in comp["comparisons"] if "maximum_absolute_difference" in c]
    if not rows:
        return None
    labels = [SHORT_LABELS.get(c["case"], c["case"]) for c in rows]
    values = [max(c["maximum_absolute_difference"], 1e-16) for c in rows]
    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    colors = ["#c0392b" if c.get("status") == "FAIL" else "#2874a6" for c in rows]
    ax.bar(range(len(rows)), values, color=colors, width=0.62)
    ax.set_yscale("log")
    ax.axhline(comp["tolerance"], color="#c0392b", ls="--", lw=1.0, label=f"容差 {comp['tolerance']:.0e}")
    for idx, value in enumerate(values):
        ax.text(idx, value * 1.6, f"{value:.1e}", ha="center", va="bottom", fontsize=7.4, color="#34495e")
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels(labels, fontsize=8.2)
    ax.set_ylabel("25 信号最大绝对差（对数坐标）")
    ax.set_ylim(min(values) * 0.2, comp["tolerance"] * 30)
    ax.set_title("配比/容量对照工况的 Python–Simulink 逐点一致性", fontsize=12.5, fontweight="bold")
    ax.legend(fontsize=8.4, loc="upper right")
    fig.tight_layout()
    return _save(fig, "fig_capacity_mix_cross_platform.png")


def main() -> int:
    summary = json.loads((MIX_DIR / "capacity_mix_summary.json").read_text(encoding="utf-8"))
    print(mix_metrics(summary))
    print(mix_seasonal(summary))
    print(capacity_scale(summary))
    extra = cross_platform(summary)
    if extra:
        print(extra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
