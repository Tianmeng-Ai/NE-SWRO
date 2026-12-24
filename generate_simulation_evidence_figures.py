#!/usr/bin/env python3
"""Plot supplementary evidence directly from saved acceptance time-series results."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from acceptance.config import PROJECT_ROOT, load_config


plt.rcParams.update({
    "font.sans-serif": ["Arial Unicode MS", "PingFang SC", "Heiti SC", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 140,
    "savefig.dpi": 240,
    "axes.grid": True,
    "grid.alpha": 0.22,
})

FIGURE_DIR = PROJECT_ROOT / "figures" / "simulation_evidence"
RESULT_PATH = PROJECT_ROOT / "results" / "acceptance" / "simulation_evidence_analysis.json"
SCENARIOS = {
    "summer_clear": "夏季晴天",
    "summer_cloudy": "夏季多云",
    "winter_gusty": "冬季阵风",
    "transition_variable": "过渡季高波动",
    "extreme_cutout": "极端风机切出",
}


def save(fig: plt.Figure, filename: str) -> str:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / filename
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return str(path.relative_to(PROJECT_ROOT))


def load_python(name: str) -> pd.DataFrame:
    return pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / f"{name}_timeseries.csv")


def scenario_response(name: str, cfg: dict) -> tuple[str, dict]:
    data = load_python(name)
    t = data["time_s"] / 3600.0
    fig, axes = plt.subplots(5, 1, figsize=(12, 12.4), sharex=True)

    axes[0].plot(t, data["p_re_kw"], color="#3182bd", lw=0.9, label="可再生能源")
    axes[0].plot(t, data["p_ro_baseline_kw"], color="#e6550d", lw=0.8, alpha=0.85, label="直接跟随基准")
    axes[0].plot(t, data["p_ro_kw"], color="#238b45", lw=1.5, label="优化RO负荷")
    axes[0].set_ylabel("功率 / kW")
    axes[0].legend(ncol=3, fontsize=8)

    axes[1].plot(t, data["p_bess_kw"], color="#756bb1", lw=0.9, label="储能: 正充负放")
    axes[1].plot(t, data["p_grid_kw"], color="#636363", lw=0.9, label="备用电网")
    axes[1].plot(t, data["p_curtail_kw"], color="#fdae6b", lw=0.9, label="弃电")
    axes[1].axhline(0, color="black", lw=0.5)
    axes[1].set_ylabel("功率 / kW")
    axes[1].legend(ncol=3, fontsize=8)

    axes[2].plot(t, data["soc_next"], color="#6a51a3", lw=1.0, label="SOC")
    axes[2].axhline(cfg["battery"]["soc_min"], color="#cb181d", ls="--", lw=0.8, label="SOC边界")
    axes[2].axhline(cfg["battery"]["soc_max"], color="#cb181d", ls="--", lw=0.8)
    axes[2].set_ylabel("SOC")
    axes[2].legend(fontsize=8)

    axes[3].plot(t, data["tank_next_m3"], color="#2171b5", lw=1.0, label="储罐水量")
    axes[3].axhline(cfg["water_tank"]["reserve_min_m3"], color="#cb181d", ls="--", lw=0.8, label="安全储量")
    ax_flow = axes[3].twinx()
    ax_flow.grid(False)
    ax_flow.plot(t, data["permeate_m3_h"], color="#31a354", lw=0.8, alpha=0.8, label="产水流量")
    if "water_demand_m3_h" in data:
        ax_flow.plot(t, data["water_demand_m3_h"], color="#fd8d3c", lw=0.8, alpha=0.8, label="用水需求")
    axes[3].set_ylabel("储罐 / m³")
    ax_flow.set_ylabel("流量 / (m³/h)")
    lines = axes[3].get_lines()[:2] + ax_flow.get_lines()
    axes[3].legend(lines, [line.get_label() for line in lines], ncol=4, fontsize=7, loc="best")

    axes[4].plot(t, data["sec_kwh_m3"], color="#2c7fb8", lw=1.0, label="SEC")
    ax_tds = axes[4].twinx()
    ax_tds.grid(False)
    ax_tds.plot(t, data["permeate_tds_mg_l"], color="#d95f0e", lw=0.9, label="产水TDS")
    ax_tds.axhline(cfg["ro"]["permeate_tds_limit_mg_l"], color="#cb181d", ls="--", lw=0.8, label="TDS上限")
    axes[4].set(xlabel="时间 / h", ylabel="SEC / (kWh/m³)")
    ax_tds.set_ylabel("TDS / (mg/L)")
    lines = axes[4].get_lines() + ax_tds.get_lines()
    axes[4].legend(lines, [line.get_label() for line in lines], ncol=3, fontsize=8, loc="best")

    fig.suptitle(f"{SCENARIOS[name]}工况完整仿真响应", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    stats = {
        "samples": int(len(data)),
        "renewable_energy_kwh": float(np.trapezoid(data["p_re_kw"], t)),
        "grid_energy_kwh": float(np.trapezoid(data["p_grid_kw"], t)),
        "curtailment_energy_kwh": float(np.trapezoid(data["p_curtail_kw"], t)),
        "soc_min": float(data["soc_next"].min()),
        "soc_max": float(data["soc_next"].max()),
        "tank_min_m3": float(data["tank_next_m3"].min()),
        "tds_max_mg_l": float(data["permeate_tds_mg_l"].max()),
    }
    return save(fig, f"{name}_full_response.png"), stats


def annual_seasonal_windows(annual: pd.DataFrame, cfg: dict) -> str:
    index = pd.date_range("2025-01-01", periods=len(annual), freq="h")
    annual = annual.copy()
    annual.index = index
    starts = ["2025-01-15", "2025-04-15", "2025-07-15", "2025-10-15"]
    labels = ["冬季窗口", "春季窗口", "夏季窗口", "秋季窗口"]
    fig, axes = plt.subplots(4, 2, figsize=(13, 12), sharex=False)
    for row, (start, label) in enumerate(zip(starts, labels)):
        window = annual.loc[start:pd.Timestamp(start) + pd.Timedelta(hours=167)]
        x = np.arange(len(window))
        axes[row, 0].plot(x, window["p_re_kw"], color="#3182bd", lw=0.8, label="可再生能源")
        axes[row, 0].plot(x, window["p_ro_kw"], color="#238b45", lw=1.1, label="RO负荷")
        axes[row, 0].plot(x, window["p_grid_kw"], color="#636363", lw=0.8, label="备用电网")
        axes[row, 0].set_ylabel(f"{label}\n功率 / kW")
        axes[row, 1].plot(x, window["soc_next"], color="#6a51a3", lw=0.9, label="SOC")
        axes[row, 1].axhline(cfg["battery"]["soc_min"], color="#cb181d", ls="--", lw=0.6)
        axes[row, 1].axhline(cfg["battery"]["soc_max"], color="#cb181d", ls="--", lw=0.6)
        ax_tank = axes[row, 1].twinx()
        ax_tank.grid(False)
        ax_tank.plot(x, window["tank_next_m3"], color="#2171b5", lw=0.8, alpha=0.75, label="储罐")
        axes[row, 1].set_ylabel("SOC")
        ax_tank.set_ylabel("储罐 / m³")
        if row == 0:
            axes[row, 0].legend(ncol=3, fontsize=7)
            lines = axes[row, 1].get_lines()[:1] + ax_tank.get_lines()
            axes[row, 1].legend(lines, [line.get_label() for line in lines], ncol=2, fontsize=7)
        axes[row, 0].set_xlabel("窗口内小时")
        axes[row, 1].set_xlabel("窗口内小时")
    fig.suptitle("8760小时结果中的四季代表周连续响应", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return save(fig, "annual_seasonal_windows.png")


def annual_daily_statistics(annual: pd.DataFrame, cfg: dict) -> tuple[str, dict]:
    annual = annual.copy()
    annual.index = pd.date_range("2025-01-01", periods=len(annual), freq="h")
    daily_sum = annual.resample("D").sum()
    daily_min = annual.resample("D").min()
    daily_max = annual.resample("D").max()
    x = np.arange(len(daily_sum)) + 1
    fig, axes = plt.subplots(4, 1, figsize=(12.5, 11), sharex=True)
    axes[0].plot(x, daily_sum["p_re_kw"] / 1000, label="新能源发电", lw=0.8)
    axes[0].plot(x, daily_sum["p_ro_kw"] / 1000, label="RO耗电", lw=0.8)
    axes[0].plot(x, daily_sum["p_grid_kw"] / 1000, label="备用电网", lw=0.8)
    axes[0].plot(x, daily_sum["p_curtail_kw"] / 1000, label="弃电", lw=0.8)
    axes[0].set_ylabel("日能量 / MWh")
    axes[0].legend(ncol=4, fontsize=8)
    axes[1].plot(x, daily_sum["permeate_m3_h"], color="#31a354", lw=0.9, label="日产水量")
    axes[1].set_ylabel("日产水 / m³")
    axes[1].legend(fontsize=8)
    axes[2].plot(x, daily_min["soc_next"], color="#6a51a3", lw=0.8, label="日最低SOC")
    axes[2].plot(x, daily_max["soc_next"], color="#9e9ac8", lw=0.8, label="日最高SOC")
    axes[2].axhline(cfg["battery"]["soc_min"], color="#cb181d", ls="--", lw=0.7)
    axes[2].axhline(cfg["battery"]["soc_max"], color="#cb181d", ls="--", lw=0.7)
    axes[2].set_ylabel("SOC")
    axes[2].legend(ncol=2, fontsize=8)
    axes[3].plot(x, daily_min["tank_next_m3"], color="#2171b5", lw=0.9, label="日最低储罐")
    axes[3].axhline(cfg["water_tank"]["reserve_min_m3"], color="#cb181d", ls="--", lw=0.7, label="安全储量")
    axes[3].set(xlabel="年内日序", ylabel="储罐 / m³")
    axes[3].legend(fontsize=8)
    fig.suptitle("8760小时仿真结果的逐日能量、产水与边界统计", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    summary = {
        "daily_grid_peak_mwh": float((daily_sum["p_grid_kw"] / 1000).max()),
        "daily_curtailment_peak_mwh": float((daily_sum["p_curtail_kw"] / 1000).max()),
        "daily_water_min_m3": float(daily_sum["permeate_m3_h"].min()),
        "daily_water_max_m3": float(daily_sum["permeate_m3_h"].max()),
        "tank_min_day": str(daily_min["tank_next_m3"].idxmin().date()),
    }
    return save(fig, "annual_daily_statistics.png"), summary


def annual_cumulative(annual: pd.DataFrame) -> str:
    x = np.arange(len(annual)) / 24.0
    renewable_used = annual["p_re_kw"] - annual["p_curtail_kw"]
    fig, axes = plt.subplots(2, 1, figsize=(12, 7.8), sharex=True)
    axes[0].plot(x, annual["p_re_kw"].cumsum() / 1000, label="新能源发电")
    axes[0].plot(x, renewable_used.cumsum() / 1000, label="新能源有效利用")
    axes[0].plot(x, annual["p_ro_kw"].cumsum() / 1000, label="RO耗电")
    axes[0].plot(x, annual["p_grid_kw"].cumsum() / 1000, label="备用电网")
    axes[0].plot(x, annual["p_curtail_kw"].cumsum() / 1000, label="弃电")
    axes[0].set_ylabel("累计能量 / MWh")
    axes[0].legend(ncol=3, fontsize=8)
    axes[1].plot(x, annual["permeate_m3_h"].cumsum() / 1000, color="#31a354", label="累计产水")
    if "water_demand_m3_h" in annual:
        axes[1].plot(x, annual["water_demand_m3_h"].cumsum() / 1000, color="#fd8d3c", label="累计用水需求")
    axes[1].set(xlabel="年内日序", ylabel="累计水量 / 10³m³")
    axes[1].legend(fontsize=8)
    fig.suptitle("8760小时仿真的累计能量与水量曲线", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return save(fig, "annual_cumulative_energy_water.png")


def annual_operating_points(annual: pd.DataFrame) -> str:
    fig, axes = plt.subplots(2, 2, figsize=(12, 9.3))
    hb = axes[0, 0].hexbin(annual["p_re_kw"], annual["p_ro_kw"], gridsize=35, mincnt=1, cmap="Blues")
    axes[0, 0].set(xlabel="新能源功率 / kW", ylabel="RO功率 / kW", title="新能源与RO运行点密度")
    fig.colorbar(hb, ax=axes[0, 0], label="小时数")
    axes[0, 1].scatter(annual["p_re_kw"] - annual["p_ro_kw"], annual["p_bess_kw"], c=annual["soc_next"], s=7, alpha=0.35, cmap="viridis")
    axes[0, 1].set(xlabel="新能源-RO功率 / kW", ylabel="储能功率 / kW", title="功率缺额、储能与SOC")
    sc = axes[1, 0].scatter(annual["soc_next"], annual["tank_next_m3"], c=annual["p_grid_kw"], s=7, alpha=0.35, cmap="magma_r")
    axes[1, 0].set(xlabel="SOC", ylabel="储罐水量 / m³", title="电储能与水储能联合状态")
    fig.colorbar(sc, ax=axes[1, 0], label="电网功率 / kW")
    sc2 = axes[1, 1].scatter(annual["feed_temp_c"], annual["permeate_tds_mg_l"], c=annual["sec_kwh_m3"], s=8, alpha=0.45, cmap="cividis")
    axes[1, 1].set(xlabel="原水温度 / °C", ylabel="产水TDS / (mg/L)", title="水质与单位产水能耗运行点")
    fig.colorbar(sc2, ax=axes[1, 1], label="SEC / (kWh/m³)")
    fig.suptitle("8760小时真实仿真运行点分布", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return save(fig, "annual_operating_points.png")


def cross_platform_overlay() -> tuple[str, dict]:
    names = ["summer_cloudy", "extreme_cutout"]
    fig, axes = plt.subplots(3, 2, figsize=(13, 9.5), sharex="col")
    maximum = 0.0
    for col, name in enumerate(names):
        py = load_python(name)
        sl = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "simulink" / f"{name}_timeseries.csv")
        t = py["time_s"] / 3600.0
        series = [("p_bess_kw", "储能功率 / kW"), ("soc_next", "SOC"), ("tank_next_m3", "储罐 / m³")]
        for row, (signal, ylabel) in enumerate(series):
            axes[row, col].plot(t, py[signal], color="#3182bd", lw=1.0, label="Python")
            axes[row, col].plot(t, sl[signal], color="#e6550d", lw=0, marker="o", markersize=1.6, markevery=12, label="Simulink")
            axes[row, col].set_ylabel(ylabel)
            maximum = max(maximum, float(np.max(np.abs(py[signal].to_numpy() - sl[signal].to_numpy()))))
        axes[0, col].set_title(SCENARIOS[name])
        axes[0, col].legend(ncol=2, fontsize=8)
        axes[2, col].set_xlabel("时间 / h")
    fig.suptitle("Python与Simulink真实时序叠加对比", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return save(fig, "cross_platform_overlay.png"), {"selected_signal_max_abs_error": maximum}


def main() -> None:
    cfg = load_config()
    output: dict[str, object] = {
        "schema_version": "1.0",
        "data_policy": "All figures are derived directly from saved acceptance time-series CSV outputs.",
        "python_source_directory": "results/acceptance/python",
        "simulink_source_directory": "results/acceptance/simulink",
        "figures": {},
        "scenario_statistics": {},
    }
    for name in SCENARIOS:
        path, stats = scenario_response(name, cfg)
        output["figures"][f"{name}_full_response"] = path
        output["scenario_statistics"][name] = stats
    annual = load_python("annual_8760")
    output["figures"]["annual_seasonal_windows"] = annual_seasonal_windows(annual, cfg)
    daily_path, daily_stats = annual_daily_statistics(annual, cfg)
    output["figures"]["annual_daily_statistics"] = daily_path
    output["daily_statistics"] = daily_stats
    output["figures"]["annual_cumulative_energy_water"] = annual_cumulative(annual)
    output["figures"]["annual_operating_points"] = annual_operating_points(annual)
    overlay_path, overlay_stats = cross_platform_overlay()
    output["figures"]["cross_platform_overlay"] = overlay_path
    output["cross_platform_overlay"] = overlay_stats
    RESULT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
