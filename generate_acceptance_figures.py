#!/usr/bin/env python3
"""Generate acceptance evidence figures from versioned result files."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from acceptance.config import PROJECT_ROOT


plt.rcParams.update({
    "font.sans-serif": ["Arial Unicode MS", "PingFang SC", "Heiti SC", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 140,
    "savefig.dpi": 220,
})


def plot_scenario(name: str = "summer_cloudy") -> Path:
    data = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / f"{name}_timeseries.csv")
    time_h = data["time_s"] / 3600.0
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)
    axes[0].plot(time_h, data["p_re_kw"], color="#2b8cbe", lw=1.0, label="可再生能源")
    axes[0].plot(time_h, data["p_ro_baseline_kw"], color="#ef6548", lw=0.9, alpha=0.8, label="直接跟随基准")
    axes[0].plot(time_h, data["p_ro_kw"], color="#238b45", lw=1.6, label="约束优化负荷")
    axes[0].set_ylabel("功率 / kW")
    axes[0].legend(ncol=3, loc="upper right")
    axes[0].grid(alpha=0.25)

    axes[1].plot(time_h, data["p_bess_kw"], color="#756bb1", lw=1.0, label="储能功率（正充负放）")
    axes[1].plot(time_h, data["p_grid_kw"], color="#636363", lw=1.0, label="备用电网")
    axes[1].plot(time_h, data["p_curtail_kw"], color="#fdae6b", lw=0.9, label="弃电")
    axes[1].axhline(0, color="black", lw=0.5)
    axes[1].set_ylabel("功率 / kW")
    axes[1].legend(ncol=3, loc="upper right")
    axes[1].grid(alpha=0.25)

    axes[2].plot(time_h, data["soc_next"], color="#6a51a3", lw=1.2, label="SOC")
    axes[2].axhline(0.15, color="#cb181d", ls="--", lw=0.8)
    axes[2].axhline(0.90, color="#cb181d", ls="--", lw=0.8)
    axes[2].set_ylabel("SOC")
    axes[2].set_ylim(0.1, 0.95)
    axes[2].grid(alpha=0.25)

    axes[3].plot(time_h, data["tank_next_m3"], color="#2171b5", lw=1.2, label="产水储罐")
    axes[3].axhline(100, color="#cb181d", ls="--", lw=0.8, label="安全储量")
    axes[3].set_ylabel("储罐 / m³")
    axes[3].set_xlabel("时间 / h")
    axes[3].legend(loc="upper right")
    axes[3].grid(alpha=0.25)
    fig.suptitle(f"验收场景运行曲线：{name}", fontsize=14, fontweight="bold")
    fig.tight_layout()
    out = PROJECT_ROOT / "figures" / "acceptance_scenario_detail.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_summary() -> Path:
    summary = json.loads((PROJECT_ROOT / "results" / "acceptance" / "python" / "python_acceptance_summary.json").read_text(encoding="utf-8"))
    items = summary["scenario_summaries"]
    names = [item["scenario"] for item in items]
    cv = [item["metrics"]["cv_suppression"] * 100 for item in items]
    ramp = [item["metrics"]["ramp_suppression"] * 100 for item in items]
    utilization = [item["metrics"]["renewable_utilization"] * 100 for item in items]
    grid = [item["metrics"]["grid_energy_share"] * 100 for item in items]
    x = np.arange(len(names))
    fig, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    axes[0].bar(x - 0.18, cv, 0.36, color="#3182bd", label="CV抑制率")
    axes[0].bar(x + 0.18, ramp, 0.36, color="#31a354", label="爬坡抑制率")
    axes[0].axhline(20, color="#cb181d", ls="--", lw=1.2, label="验收线20%")
    axes[0].set_ylabel("抑制率 / %")
    axes[0].set_ylim(0, 108)
    axes[0].legend(ncol=3)
    axes[0].grid(axis="y", alpha=0.25)
    axes[1].bar(x - 0.18, utilization, 0.36, color="#74c476", label="新能源利用率")
    axes[1].bar(x + 0.18, grid, 0.36, color="#969696", label="备用电网能量占比")
    axes[1].set_ylabel("比例 / %")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(names, rotation=15, ha="right")
    axes[1].legend(ncol=2)
    axes[1].grid(axis="y", alpha=0.25)
    fig.suptitle("典型工况验收指标汇总", fontsize=14, fontweight="bold")
    fig.tight_layout()
    out = PROJECT_ROOT / "figures" / "acceptance_metrics_summary.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


if __name__ == "__main__":
    (PROJECT_ROOT / "figures").mkdir(exist_ok=True)
    print(plot_scenario())
    print(plot_summary())
