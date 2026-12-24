#!/usr/bin/env python3
"""Generate additional evidence figures and sensitivity data for the long report."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from acceptance.config import PROJECT_ROOT, load_config
from acceptance.metrics import evaluate_case
from acceptance.model import pv_power, ro_operating_point, simulate_case, wind_power


plt.rcParams.update({
    "font.sans-serif": ["Arial Unicode MS", "PingFang SC", "Heiti SC", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 140,
    "savefig.dpi": 220,
    "axes.grid": True,
    "grid.alpha": 0.22,
})

FIGURE_DIR = PROJECT_ROOT / "figures" / "extended_report"
RESULT_PATH = PROJECT_ROOT / "results" / "acceptance" / "extended_report_analysis.json"
SCENARIOS = ["summer_clear", "summer_cloudy", "winter_gusty", "transition_variable", "extreme_cutout"]


def _save(fig: plt.Figure, name: str) -> str:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / name
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return str(path.relative_to(PROJECT_ROOT))


def scenario_inputs() -> str:
    fig, axes = plt.subplots(len(SCENARIOS), 2, figsize=(12, 13), sharex=True)
    for row, name in enumerate(SCENARIOS):
        data = pd.read_csv(PROJECT_ROOT / "data" / "acceptance" / f"{name}.csv")
        time_h = data["time_s"] / 3600.0
        axes[row, 0].plot(time_h, data["irradiance_w_m2"], color="#f39c12", lw=0.9)
        axes[row, 0].set_ylabel(f"{name}\nW/m²")
        axes[row, 0].set_ylim(0, 1150)
        axes[row, 1].plot(time_h, data["wind_speed_m_s"], color="#2874a6", lw=0.9)
        axes[row, 1].axhline(25, color="#c0392b", ls="--", lw=0.7)
        axes[row, 1].set_ylabel("m/s")
        axes[row, 1].set_ylim(0, 31)
    axes[0, 0].set_title("太阳辐照度")
    axes[0, 1].set_title("参考高度风速（虚线为切出阈值）")
    axes[-1, 0].set_xlabel("时间 / h")
    axes[-1, 1].set_xlabel("时间 / h")
    fig.suptitle("五类参数化验收场景输入特征", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return _save(fig, "scenario_inputs.png")


def source_characteristics(cfg: dict) -> str:
    irradiance = np.linspace(0, 1100, 180)
    pv_10 = [pv_power(g, 10, 5, cfg) for g in irradiance]
    pv_25 = [pv_power(g, 25, 5, cfg) for g in irradiance]
    pv_40 = [pv_power(g, 40, 5, cfg) for g in irradiance]
    wind = np.linspace(0, 30, 240)
    p_wind = [wind_power(v, cfg) for v in wind]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    axes[0].plot(irradiance, pv_10, label="环境温度10°C")
    axes[0].plot(irradiance, pv_25, label="环境温度25°C")
    axes[0].plot(irradiance, pv_40, label="环境温度40°C")
    axes[0].set(xlabel="辐照度 / (W/m²)", ylabel="光伏功率 / kW", title="光伏温度修正功率曲线")
    axes[0].legend()
    axes[1].plot(wind, p_wind, color="#2874a6", lw=1.5)
    axes[1].axvline(cfg["wind"]["cut_in_m_s"], color="#7f8c8d", ls="--", label="切入")
    axes[1].axvline(cfg["wind"]["rated_m_s"], color="#27ae60", ls="--", label="额定")
    axes[1].axvline(cfg["wind"]["cut_out_m_s"], color="#c0392b", ls="--", label="切出")
    axes[1].set(xlabel="参考高度风速 / (m/s)", ylabel="风电功率 / kW", title="风机分段功率曲线")
    axes[1].legend()
    fig.suptitle("新能源出力模型静态特性", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "source_characteristics.png")


def ro_map(cfg: dict) -> str:
    powers = np.arange(cfg["ro"]["min_power_kw"], cfg["ro"]["max_power_kw"] + 1, 5)
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.2), sharex=True)
    cases = [(7, 34000), (20, 35000), (30, 38000)]
    colors = ["#2c7fb8", "#41ab5d", "#d95f0e"]
    for (temp, tds), color in zip(cases, colors):
        pts = [ro_operating_point(float(p), temp, tds, cfg) for p in powers]
        label = f"{temp}°C, {tds/1000:.0f} g/L"
        axes[0, 0].plot(powers, [p["permeate_m3_h"] for p in pts], color=color, label=label)
        axes[0, 1].plot(powers, [p["sec_kwh_m3"] for p in pts], color=color, label=label)
        axes[1, 0].plot(powers, [p["pressure_bar"] for p in pts], color=color, label=label)
        axes[1, 1].plot(powers, [p["permeate_tds_mg_l"] for p in pts], color=color, label=label)
    axes[0, 0].set(ylabel="产水量 / (m³/h)", title="产水量")
    axes[0, 1].set(ylabel="SEC / (kWh/m³)", title="单位产水能耗")
    axes[1, 0].set(xlabel="RO功率 / kW", ylabel="压力 / bar", title="等效运行压力")
    axes[1, 1].set(xlabel="RO功率 / kW", ylabel="产水TDS / (mg/L)", title="产水盐度")
    axes[1, 1].axhline(cfg["ro"]["permeate_tds_limit_mg_l"], color="#c0392b", ls="--", label="水质上限")
    axes[0, 0].legend(fontsize=8)
    axes[1, 1].legend(fontsize=8)
    fig.suptitle("RO系统级运行特性图谱", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "ro_operating_map.png")


def monthly_energy(annual: pd.DataFrame) -> tuple[str, list[dict]]:
    index = pd.date_range("2025-01-01", periods=len(annual), freq="h")
    temp = annual.copy()
    temp.index = index
    rows = []
    for month, group in temp.groupby(temp.index.month):
        rows.append({
            "month": int(month),
            "renewable_mwh": float(group["p_re_available_kw"].sum() / 1000.0),
            "ro_mwh": float(group["p_ro_kw"].sum() / 1000.0),
            "grid_mwh": float(group["p_grid_kw"].sum() / 1000.0),
            "curtailment_mwh": float((group["p_curtail_kw"] + group["p_export_curtail_kw"]).sum() / 1000.0),
            "water_km3": float(group["permeate_m3_h"].sum() / 1000.0),
        })
    frame = pd.DataFrame(rows)
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 7.6), sharex=True)
    months = frame["month"]
    axes[0].bar(months - 0.27, frame["renewable_mwh"], 0.27, label="可再生能源", color="#2c7fb8")
    axes[0].bar(months, frame["ro_mwh"], 0.27, label="RO耗电", color="#41ab5d")
    axes[0].bar(months + 0.27, frame["grid_mwh"], 0.27, label="备用电网", color="#969696")
    axes[0].set_ylabel("能量 / MWh")
    axes[0].legend(ncol=3)
    axes[1].bar(months - 0.18, frame["curtailment_mwh"], 0.36, label="弃电", color="#fdae6b")
    axes[1].bar(months + 0.18, frame["water_km3"], 0.36, label="产水量", color="#74c476")
    axes[1].set_ylabel("MWh 或 10³m³")
    axes[1].set_xlabel("月份")
    axes[1].set_xticks(range(1, 13))
    axes[1].legend(ncol=2)
    fig.suptitle("8760小时工况月度能量与产水统计", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "annual_monthly_energy.png"), rows


def annual_duration(annual: pd.DataFrame, cfg: dict) -> str:
    exceed = np.linspace(0, 100, len(annual), endpoint=False)
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.0))
    axes[0, 0].plot(exceed, np.sort(annual["p_re_kw"])[::-1], label="可再生能源")
    axes[0, 0].plot(exceed, np.sort(annual["p_ro_kw"])[::-1], label="RO优化负荷")
    axes[0, 0].set(xlabel="超越概率 / %", ylabel="功率 / kW", title="功率持续曲线")
    axes[0, 0].legend()
    axes[0, 1].plot(exceed, np.sort(annual["soc_next"])[::-1], color="#6a51a3")
    axes[0, 1].axhline(cfg["battery"]["soc_min"], color="#c0392b", ls="--")
    axes[0, 1].axhline(cfg["battery"]["soc_max"], color="#c0392b", ls="--")
    axes[0, 1].set(xlabel="超越概率 / %", ylabel="SOC", title="SOC持续曲线")
    axes[1, 0].plot(exceed, np.sort(annual["tank_next_m3"])[::-1], color="#2171b5")
    axes[1, 0].axhline(cfg["water_tank"]["reserve_min_m3"], color="#c0392b", ls="--")
    axes[1, 0].set(xlabel="超越概率 / %", ylabel="储罐水量 / m³", title="储罐持续曲线")
    axes[1, 1].hist(annual["p_bess_kw"], bins=45, color="#756bb1", alpha=0.85)
    axes[1, 1].set(xlabel="储能功率 / kW（正充负放）", ylabel="小时数", title="储能功率分布")
    fig.suptitle("8760小时状态分布与持续曲线", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "annual_state_duration.png")


def annual_energy_flow(annual: pd.DataFrame) -> tuple[str, dict]:
    total_curtail = float((annual["p_curtail_kw"] + annual["p_export_curtail_kw"]).sum() / 1000.0)
    values = {
        "renewable_available_mwh": float(annual["p_re_available_kw"].sum() / 1000.0),
        "renewable_usable_mwh": float(annual["p_re_kw"].sum() / 1000.0),
        "renewable_used_mwh": float(annual["p_re_available_kw"].sum() / 1000.0) - total_curtail,
        "curtailment_mwh": total_curtail,
        "export_limit_curtailment_mwh": float(annual["p_export_curtail_kw"].sum() / 1000.0),
        "bus_curtailment_mwh": float(annual["p_curtail_kw"].sum() / 1000.0),
        "ro_mwh": float(annual["p_ro_kw"].sum() / 1000.0),
        "grid_mwh": float(annual["p_grid_kw"].sum() / 1000.0),
        "battery_throughput_mwh": float(annual["p_bess_kw"].abs().sum() / 1000.0),
        "water_km3": float(annual["permeate_m3_h"].sum() / 1000.0),
    }
    labels = ["新能源可用", "并网可用", "有效利用", "总弃电", "RO耗电", "备用电网", "储能吞吐"]
    keys = ["renewable_available_mwh", "renewable_usable_mwh", "renewable_used_mwh",
            "curtailment_mwh", "ro_mwh", "grid_mwh", "battery_throughput_mwh"]
    data = [values[k] for k in keys]
    colors = ["#2c7fb8", "#6baed6", "#41ab5d", "#fdae6b", "#238b45", "#969696", "#756bb1"]
    fig, ax = plt.subplots(figsize=(10.8, 5.4))
    bars = ax.barh(labels[::-1], data[::-1], color=colors[::-1])
    for bar, value in zip(bars, data[::-1]):
        ax.text(bar.get_width() + max(data) * 0.012, bar.get_y() + bar.get_height()/2, f"{value:,.0f} MWh", va="center")
    ax.set_xlim(0, max(data) * 1.16)
    ax.set_xlabel("年度累计能量 / MWh")
    ax.set_title(f"年度能量流汇总（产水 {values['water_km3']:.1f}×10³ m³）", fontweight="bold")
    fig.tight_layout()
    return _save(fig, "annual_energy_flow.png"), values


def cross_platform_error() -> tuple[str, dict]:
    signals = [
        "p_pv_kw", "p_wind_kw", "p_re_available_kw", "p_re_kw", "p_export_curtail_kw",
        "p_ro_baseline_kw", "p_ro_kw", "p_bess_kw", "p_curtail_kw", "p_grid_kw",
        "soc_next", "tank_next_m3", "permeate_m3_h", "sec_kwh_m3", "permeate_tds_mg_l",
        "forecast_kw", "power_balance_residual_kw", "pressure_bar", "recovery", "objective",
        "water_shortage_m3", "p_bess_loss_kw", "p_bess_aux_kw", "soh_next", "throughput_next_kwh",
    ]
    rows = list(SCENARIOS) + ["annual_8760"]
    matrix = []
    detailed = {}
    for name in rows:
        py = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / f"{name}_timeseries.csv")
        sl = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "simulink" / f"{name}_timeseries.csv")
        row = [float(np.max(np.abs(py[s].to_numpy() - sl[s].to_numpy()))) for s in signals]
        matrix.append(row)
        detailed[name] = dict(zip(signals, row))
    arr = np.maximum(np.array(matrix), 1e-16)
    fig, ax = plt.subplots(figsize=(14, 5.4))
    im = ax.imshow(np.log10(arr), aspect="auto", cmap="viridis", vmin=-16, vmax=-6)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(rows)
    ax.set_xticks(range(len(signals)))
    ax.set_xticklabels(signals, rotation=60, ha="right", fontsize=7)
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("log10(最大绝对差异)")
    ax.set_title("Python与Simulink逐信号最大绝对差异（25信号，含年度）", fontweight="bold")
    fig.tight_layout()
    return _save(fig, "cross_platform_error.png"), detailed


def extreme_detail() -> str:
    inputs = pd.read_csv(PROJECT_ROOT / "data" / "acceptance" / "extreme_cutout.csv")
    data = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / "extreme_cutout_timeseries.csv")
    t = data["time_s"] / 3600.0
    fig, axes = plt.subplots(4, 1, figsize=(11.5, 9.2), sharex=True)
    axes[0].plot(t, inputs["wind_speed_m_s"], color="#2874a6")
    axes[0].axhline(25, color="#c0392b", ls="--", label="切出阈值")
    axes[0].set_ylabel("风速 / (m/s)")
    axes[0].legend()
    axes[1].plot(t, data["p_re_kw"], label="可再生能源")
    axes[1].plot(t, data["p_ro_kw"], label="RO负荷", lw=1.5)
    axes[1].set_ylabel("功率 / kW")
    axes[1].legend(ncol=2)
    axes[2].plot(t, data["p_bess_kw"], label="储能（正充负放）")
    axes[2].plot(t, data["p_grid_kw"], label="备用电网")
    axes[2].plot(t, data["p_curtail_kw"], label="弃电")
    axes[2].set_ylabel("功率 / kW")
    axes[2].legend(ncol=3)
    axes[3].plot(t, data["soc_next"], color="#6a51a3", label="SOC")
    axes[3].axhline(0.15, color="#c0392b", ls="--")
    axes[3].set(xlabel="时间 / h", ylabel="SOC")
    fig.suptitle("极端风机切出场景的安全边界响应", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "extreme_cutout_detail.png")


def sensitivity(cfg: dict, annual_inputs: pd.DataFrame) -> tuple[str, list[dict]]:
    designs = [
        (600.0, 200.0), (900.0, 300.0), (1200.0, 400.0),
        (1500.0, 400.0), (1800.0, 500.0),
    ]
    rows = []
    for capacity, power in designs:
        candidate = copy.deepcopy(cfg)
        candidate["battery"]["capacity_kwh"] = capacity
        candidate["battery"]["max_power_kw"] = power
        result = simulate_case(annual_inputs, candidate)
        summary = evaluate_case(result, candidate, f"sensitivity_{int(capacity)}_{int(power)}")
        metrics = summary["metrics"]
        rows.append({
            "capacity_kwh": capacity,
            "power_kw": power,
            "grid_share": metrics["grid_energy_share"],
            "renewable_utilization": metrics["renewable_utilization"],
            "cv_suppression": metrics["cv_suppression"],
            "ramp_suppression": metrics["ramp_suppression"],
            "tank_min_m3": metrics["tank_min_m3"],
            "soc_min": metrics["soc_min"],
            "status": summary["status"],
        })
    frame = pd.DataFrame(rows)
    labels = [f"{int(r.capacity_kwh)}kWh\n{int(r.power_kw)}kW" for r in frame.itertuples()]
    x = np.arange(len(frame))
    fig, axes = plt.subplots(2, 1, figsize=(10.8, 7.4), sharex=True)
    axes[0].plot(x, frame["grid_share"] * 100, marker="o", label="备用电网占比")
    axes[0].plot(x, frame["renewable_utilization"] * 100, marker="s", label="新能源利用率")
    axes[0].set_ylabel("比例 / %")
    axes[0].legend(ncol=2)
    axes[1].plot(x, frame["tank_min_m3"], marker="o", color="#2171b5", label="最低储罐")
    axes[1].axhline(cfg["water_tank"]["reserve_min_m3"], color="#c0392b", ls="--", label="安全储量")
    axes[1].set_ylabel("储罐水量 / m³")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels)
    axes[1].set_xlabel("储能容量/功率组合")
    axes[1].legend(ncol=2)
    fig.suptitle("储能配置敏感性（同一8760小时基准输入）", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "battery_sensitivity.png"), rows


def acceptance_heatmap() -> str:
    summary = json.loads((PROJECT_ROOT / "results" / "acceptance" / "python" / "python_acceptance_summary.json").read_text(encoding="utf-8"))
    items = summary["scenario_summaries"] + [summary["annual_summary"]]
    checks = list(items[0]["checks"].keys())
    arr = np.array([[1 if item["checks"][key] else 0 for key in checks] for item in items])
    fig, ax = plt.subplots(figsize=(13, 4.4))
    ax.imshow(arr, aspect="auto", cmap=plt.matplotlib.colors.ListedColormap(["#c0392b", "#2ca25f"]), vmin=0, vmax=1)
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([item["scenario"] for item in items])
    ax.set_xticks(range(len(checks)))
    ax.set_xticklabels(checks, rotation=45, ha="right", fontsize=8)
    for i in range(arr.shape[0]):
        for j in range(arr.shape[1]):
            ax.text(j, i, "PASS" if arr[i, j] else "FAIL", ha="center", va="center", color="white", fontsize=6.5, fontweight="bold")
    ax.set_title("场景-硬约束验收矩阵", fontweight="bold")
    fig.tight_layout()
    return _save(fig, "acceptance_heatmap.png")


def main() -> None:
    cfg = load_config()
    annual_inputs = pd.read_csv(PROJECT_ROOT / "data" / "acceptance" / "annual_8760.csv")
    annual = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / "annual_8760_timeseries.csv")
    output: dict[str, object] = {"schema_version": "1.0", "analysis_scope": "supplementary report analysis"}
    output["figures"] = {
        "scenario_inputs": scenario_inputs(),
        "source_characteristics": source_characteristics(cfg),
        "ro_operating_map": ro_map(cfg),
        "annual_state_duration": annual_duration(annual, cfg),
        "extreme_cutout_detail": extreme_detail(),
        "acceptance_heatmap": acceptance_heatmap(),
    }
    monthly_path, monthly_rows = monthly_energy(annual)
    flow_path, flow = annual_energy_flow(annual)
    cross_path, cross = cross_platform_error()
    sensitivity_path, sensitivity_rows = sensitivity(cfg, annual_inputs)
    output["figures"].update({
        "annual_monthly_energy": monthly_path,
        "annual_energy_flow": flow_path,
        "cross_platform_error": cross_path,
        "battery_sensitivity": sensitivity_path,
    })
    output["monthly"] = monthly_rows
    output["annual_energy_flow"] = flow
    output["cross_platform_error"] = cross
    output["battery_sensitivity"] = sensitivity_rows
    RESULT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
