#!/usr/bin/env python3
"""Plot key output signals for every acceptance test case, grouped by case.

By default the script draws, for each of the 22 acceptance cases, one figure
with the 10 key output signals (PV and wind output, grid-connected renewable
use, bus curtailment, backup grid, optimised RO load, battery power, SOC, tank
water and water shortage).  It also saves the re-simulated time series of the
eight robustness / N-1 cases and writes the LaTeX fragment
``report/case_curve_appendix.tex`` used as Appendix F.

With ``--all`` the script instead draws all 30 output signals of every case in
four grouped figures (8/8/8/6 signals), reproducing the complete curve set.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FormatStrFormatter, MaxNLocator

from acceptance.config import PROJECT_ROOT, load_config
from acceptance.model import simulate_case
from acceptance.robustness import deep_update, robustness_cases

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "Arial Unicode MS", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 140,
    "savefig.dpi": 150,
    "axes.grid": True,
    "grid.alpha": 0.0,
    "mathtext.fontset": "dejavusans",
})

OUT_DIR = PROJECT_ROOT / "figures" / "case_curves"
META_PATH = PROJECT_ROOT / "results" / "acceptance" / "case_curve_manifest.json"
TEX_PATH = PROJECT_ROOT / "report" / "case_curve_appendix.tex"
ROBUST_DIR = PROJECT_ROOT / "results" / "acceptance" / "robustness"

PRIMARY = "#1f4e79"
OVERLAY = "#c0392b"
LIMIT = "#b03a2e"
SECOND = "#7f8c8d"
ZERO = "#4d5656"

# key -> (Chinese name, y-axis label with unit)
SIGNALS: dict[str, tuple[str, str]] = {
    "p_pv_kw": ("光伏出力", "功率 / kW"),
    "p_wind_kw": ("风电出力", "功率 / kW"),
    "p_re_available_kw": ("新能源可用功率", "功率 / kW"),
    "p_re_kw": ("新能源并网可用功率", "功率 / kW"),
    "p_export_curtail_kw": ("并网上限弃电功率", "功率 / kW"),
    "p_curtail_kw": ("母线弃电功率", "功率 / kW"),
    "feed_temp_c": ("原水温度", "温度 / ℃"),
    "feed_tds_mg_l": ("原水 TDS", "TDS / (mg/L)"),
    "water_demand_m3_h": ("用水需求", "流量 / (m³/h)"),
    "p_ro_baseline_kw": ("直接跟随基准 RO 功率", "功率 / kW"),
    "p_ro_kw": ("优化 RO 功率", "功率 / kW"),
    "p_bess_kw": ("储能功率（正充负放）", "功率 / kW"),
    "p_bess_loss_kw": ("储能损耗功率", "功率 / kW"),
    "p_bess_aux_kw": ("储能 PCS 辅助功率", "功率 / kW"),
    "p_grid_kw": ("备用电网功率", "功率 / kW"),
    "soc_next": ("下一时刻 SOC", "SOC / p.u."),
    "soh_next": ("下一时刻 SOH", "SOH / p.u."),
    "throughput_next_kwh": ("累计储能吞吐电量", "电量 / kWh"),
    "unmet_power_kw": ("未满足功率", "功率 / kW"),
    "power_balance_residual_kw": ("功率平衡残差", "残差 / kW"),
    "permeate_m3_h": ("产水流量", "流量 / (m³/h)"),
    "sec_kwh_m3": ("单位产水能耗 SEC", "SEC / (kWh/m³)"),
    "permeate_tds_mg_l": ("产水 TDS", "TDS / (mg/L)"),
    "pressure_bar": ("操作压力", "压力 / bar"),
    "recovery": ("回收率", "回收率 / p.u."),
    "tank_next_m3": ("下一时刻储罐水量", "水量 / m³"),
    "water_shortage_m3": ("供水缺口", "水量 / m³"),
    "water_spill_m3": ("溢流水量", "水量 / m³"),
    "forecast_kw": ("预测可用功率", "功率 / kW"),
    "objective": ("目标函数值", "目标函数 / p.u."),
}

# (part title, signal keys)
PARTS: list[tuple[str, list[str]]] = [
    ("新能源与并网调度", [
        "p_pv_kw", "p_wind_kw", "p_re_available_kw", "forecast_kw",
        "p_re_kw", "p_export_curtail_kw", "p_curtail_kw", "p_grid_kw",
    ]),
    ("RO、储能与电状态", [
        "p_ro_baseline_kw", "p_ro_kw", "p_bess_kw", "soc_next",
        "soh_next", "throughput_next_kwh", "p_bess_loss_kw", "p_bess_aux_kw",
    ]),
    ("产水、储罐与水处理", [
        "permeate_m3_h", "water_demand_m3_h", "tank_next_m3", "water_shortage_m3",
        "water_spill_m3", "sec_kwh_m3", "permeate_tds_mg_l", "pressure_bar",
    ]),
    ("工艺参数、平衡校核与目标", [
        "recovery", "feed_temp_c", "feed_tds_mg_l", "unmet_power_kw",
        "power_balance_residual_kw", "objective",
    ]),
]

# sanity: every output column must appear exactly once, in order 01..30
ORDER = [key for _, keys in PARTS for key in keys]
assert len(ORDER) == 30 and len(set(ORDER)) == 30
assert set(ORDER) == set(SIGNALS)

# ten key signals shown in the report appendix, in display order (5 rows x 2)
KEY_SIGNALS: list[str] = [
    "p_pv_kw", "p_wind_kw",
    "p_re_kw", "p_curtail_kw",
    "p_grid_kw", "p_ro_kw",
    "p_bess_kw", "soc_next",
    "tank_next_m3", "water_shortage_m3",
]
assert len(KEY_SIGNALS) == 10 and len(set(KEY_SIGNALS)) == 10
assert all(k in SIGNALS for k in KEY_SIGNALS)

GROUP_TITLES = {
    "scenario": "五类 24 小时典型与极端工况",
    "annual": "8760 小时年度工况",
    "mix": "新能源容量配比与总容量对照工况",
    "robust": "鲁棒性与 N-1 扩展工况",
}


def limits_from(cfg: dict) -> dict[str, float]:
    return {
        "pcc": float(cfg["grid_connection"]["pcc_export_limit_kw"]),
        "soc_min": float(cfg["battery"]["soc_min"]),
        "soc_max": float(cfg["battery"]["soc_max"]),
        "bess_p": float(cfg["battery"]["max_power_kw"]),
        "ro_min": float(cfg["ro"]["min_power_kw"]),
        "ro_max": float(cfg["ro"]["max_power_kw"]),
        "ro_ship": float(cfg["ro"]["design_power_kw"]),
        "perm_design": float(cfg["ro"]["design_permeate_m3_h"]),
        "press_design": float(cfg["ro"]["design_pressure_bar"]),
        "rec_design": float(cfg["ro"]["design_recovery"]),
        "tds_limit": float(cfg["ro"]["permeate_tds_limit_mg_l"]),
        "grid_max": float(cfg["grid_backup"]["max_power_kw"]),
        "tank_reserve": float(cfg["water_tank"]["reserve_min_m3"]),
        "tank_target": float(cfg["water_tank"]["target_m3"]),
        "tank_cap": float(cfg["water_tank"]["capacity_m3"]),
        "soh_floor": 0.80,
    }


def fmt_limit(value: float, decimals: int | None = None) -> str:
    if decimals is None:
        decimals = 0 if abs(value) >= 100 else (2 if abs(value) >= 1 else 3)
    if decimals == 0:
        return f"{value:.0f}"
    return f"{value:.{decimals}f}".rstrip("0").rstrip(".")


def ref_lines(key: str, lim: dict[str, float], y: np.ndarray) -> list[tuple[float, str, str]]:
    """Return (value, legend text, kind) reference lines for a signal."""
    z = ("零线", ZERO)
    if key == "p_re_available_kw":
        return [(lim["pcc"], f"并网上限 {fmt_limit(lim['pcc'])} kW", LIMIT)]
    if key == "p_re_kw":
        return [(lim["pcc"], f"并网上限 {fmt_limit(lim['pcc'])} kW", LIMIT), (0, "零线", ZERO)]
    if key == "p_export_curtail_kw":
        return [(0, "零线", ZERO)]
    if key == "p_curtail_kw":
        return [(0, "零线", ZERO)]
    if key == "p_ro_baseline_kw":
        return [
            (lim["ro_min"], f"下限 {fmt_limit(lim['ro_min'])} kW", LIMIT),
            (lim["ro_max"], f"上限 {fmt_limit(lim['ro_max'])} kW", LIMIT),
        ]
    if key == "p_ro_kw":
        return [
            (lim["ro_min"], f"下限 {fmt_limit(lim['ro_min'])} kW", LIMIT),
            (lim["ro_max"], f"上限 {fmt_limit(lim['ro_max'])} kW", LIMIT),
        ]
    if key == "p_bess_kw":
        refs = [(lim["bess_p"], f"功率上限 {fmt_limit(lim['bess_p'])} kW", LIMIT)]
        if float(np.min(y)) < -1.0:
            refs.append((-lim["bess_p"], f"功率下限 -{fmt_limit(lim['bess_p'])} kW", LIMIT))
        refs.append((0, "零线", ZERO))
        return refs
    if key == "p_grid_kw":
        return [(0, "零线", ZERO), (lim["grid_max"], f"备用上限 {fmt_limit(lim['grid_max'])} kW", LIMIT)]
    if key == "soc_next":
        return [
            (lim["soc_min"], f"SOC 下限 {lim['soc_min']:.2f}", LIMIT),
            (lim["soc_max"], f"SOC 上限 {lim['soc_max']:.2f}", LIMIT),
        ]
    if key == "soh_next":
        return [(lim["soh_floor"], f"SOH 下限 {lim['soh_floor']:.2f}", LIMIT)]
    if key == "throughput_next_kwh":
        return []
    if key in ("p_bess_loss_kw", "p_bess_aux_kw"):
        return [(0, "零线", ZERO)]
    if key == "unmet_power_kw":
        return [(0, "零线", ZERO)]
    if key == "power_balance_residual_kw":
        return [(0, "零线", ZERO)]
    if key == "permeate_m3_h":
        return [(lim["perm_design"], f"设计产水 {fmt_limit(lim['perm_design'])} m³/h", LIMIT)]
    if key == "water_demand_m3_h":
        return []
    if key == "tank_next_m3":
        return [
            (lim["tank_reserve"], f"安全储量 {fmt_limit(lim['tank_reserve'])} m³", LIMIT),
            (lim["tank_target"], f"目标水位 {fmt_limit(lim['tank_target'])} m³", SECOND),
            (lim["tank_cap"], f"罐容 {fmt_limit(lim['tank_cap'])} m³", SECOND),
        ]
    if key == "water_shortage_m3":
        return [(0, "零线", ZERO)]
    if key == "water_spill_m3":
        return [(0, "零线", ZERO)]
    if key == "permeate_tds_mg_l":
        return [(lim["tds_limit"], f"TDS 上限 {fmt_limit(lim['tds_limit'])} mg/L", LIMIT)]
    if key == "pressure_bar":
        return [(lim["press_design"], f"设计压力 {fmt_limit(lim['press_design'])} bar", LIMIT)]
    if key == "recovery":
        return [(lim["rec_design"], f"设计回收率 {lim['rec_design']:.2f}", LIMIT)]
    if key == "objective":
        return [(0, "零线", ZERO)]
    return []


def padded_limits(y: np.ndarray, refs: list[tuple[float, str, str]]) -> tuple[float, float]:
    finite = y[np.isfinite(y)]
    lo = float(np.min(finite)) if finite.size else 0.0
    hi = float(np.max(finite)) if finite.size else 1.0
    span = hi - lo
    if span < 1e-12:
        if abs(hi) < 1e-9:
            pad = max(abs(hi) * 0.5, 1e-12)
        elif abs(hi) < 5:
            pad = max(abs(hi) * 0.05, 0.05)
        else:
            pad = abs(hi) * 0.03
    else:
        pad = span * 0.10
    lo -= pad
    hi += pad
    # Include reference lines only when they sit close to the data envelope.
    for value, _, _ in refs:
        if lo - 0.02 * (span if span > 0 else 1.0) <= value <= hi + 0.02 * (span if span > 0 else 1.0):
            lo = min(lo, value - 0.06 * max(span, pad * 2))
            hi = max(hi, value + 0.06 * max(span, pad * 2))
    return lo, hi


def draw_panel(ax, data: pd.DataFrame, t: np.ndarray, key: str, idx: int,
               lim: dict[str, float], x_span: float) -> None:
    cn, ylabel = SIGNALS[key]
    y = data[key].to_numpy(dtype=float)
    lw = 0.7 if len(data) > 2000 else 1.15
    ax.plot(t, y, color=PRIMARY, lw=lw, label=cn, zorder=3)

    # Optional comparison curve on the same physical quantity.
    if key == "forecast_kw" and "p_re_available_kw" in data:
        ax.plot(t, data["p_re_available_kw"].to_numpy(dtype=float), color=OVERLAY,
                lw=(0.6 if len(data) > 2000 else 1.0), ls="--", alpha=0.8, label="实际可用功率", zorder=2)

    handles = ax.get_lines()
    refs = ref_lines(key, lim, y)
    lo, hi = padded_limits(y, refs)
    visible = []
    for value, text, color in refs:
        if lo <= value <= hi:
            ax.axhline(value, color=color, lw=1.0, ls=":", zorder=1)
            visible.append((value, text, color))

    ax.set_ylim(lo, hi)
    ax.grid(True, color="#9aa4ae", lw=0.6, alpha=0.55)
    ax.set_axisbelow(True)
    ax.set_title(f"{idx:02d}  {key}｜{cn}", fontsize=15.2, pad=3.0, loc="left")
    ax.set_ylabel(ylabel, fontsize=13.0, labelpad=2.0)
    ax.tick_params(axis="both", labelsize=12.2, length=3.0, pad=2.0)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=6 if x_span <= 30 else 5, integer=False))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
    if key == "soh_next":
        span = float(np.max(y) - np.min(y))
        decimals = max(3, int(np.floor(-np.log10(max(span, 1e-9)))) + 1)
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)
        ax.yaxis.set_major_formatter(FormatStrFormatter(f"%.{min(decimals, 6)}f"))
    elif key in ("feed_tds_mg_l", "throughput_next_kwh"):
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)

    # legend: measured curves first, then visible reference lines
    labels = [h.get_label() for h in handles]
    leg_handles = list(handles)
    for value, text, color in visible:
        leg_handles.append(plt.Line2D([0], [0], color=color, lw=0.8, ls=":"))
        labels.append(text)
    ax.legend(leg_handles, labels, loc="best", fontsize=10.2, framealpha=0.80,
              borderpad=0.28, handlelength=1.25, labelspacing=0.22,
              handletextpad=0.40, borderaxespad=0.30)


def case_subtitle(case: dict) -> str:
    dt = case["dt_s"]
    span_h = case["duration_h"]
    dt_txt = f"{dt:.0f} s" if abs(dt - round(dt)) < 1e-6 else f"{dt:.1f} s"
    span_txt = f"{span_h:.0f} h" if abs(span_h - round(span_h)) < 1e-6 else f"{span_h:.1f} h"
    short = case["source"].rsplit("/", 1)[-1]
    return (f"样本 {case['samples']} 点 · 采样间隔 {dt_txt} · 时长 {span_txt} · "
            f"数据文件 {short}")


def fit_text_width(fig, text_artist, max_frac: float = 0.975) -> None:
    """Shrink a text artist's font size until it fits inside the figure width."""
    renderer = fig.canvas.get_renderer()
    limit = max_frac * fig.bbox.width
    for _ in range(14):
        width = text_artist.get_window_extent(renderer).width
        if width <= limit:
            break
        new_size = text_artist.get_fontsize() * max(0.86, (limit / width) * 0.985)
        if new_size < 8.0:
            break
        text_artist.set_fontsize(new_size)


def plot_case(case: dict, data: pd.DataFrame, cfg: dict) -> list[dict]:
    t = data["time_s"].to_numpy(dtype=float) / 3600.0
    x_span = float(t[-1] - t[0]) if len(t) else 24.0
    lim = limits_from(cfg)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    figures = []
    for part_idx, (part_title, keys) in enumerate(PARTS, start=1):
        fig, axes = plt.subplots(4, 2, figsize=(12.8, 12.6), sharex=True)
        fig.patch.set_facecolor("white")
        for pos, key in enumerate(keys):
            idx = ORDER.index(key) + 1
            ax = axes[pos // 2, pos % 2]
            draw_panel(ax, data, t, key, idx, lim, x_span)
            if pos >= len(keys) - 2:
                ax.set_xlabel("时间 / h", fontsize=12.8, labelpad=2.0)
        # hide unused axes (part 4 has 6 signals -> 2 empty slots)
        for pos in range(len(keys), 8):
            axes[pos // 2, pos % 2].set_visible(False)
        for pos in range(8):
            axes[pos // 2, pos % 2].tick_params(
                labelbottom=(pos // 2 == (len(keys) - 1) // 2 and pos < len(keys)))
        t_title = fig.suptitle(
            f"{case['title']} 全部输出曲线 {part_idx}/4：{part_title}",
            fontsize=21.0, fontweight="bold", y=0.997, va="top",
        )
        t_sub = fig.text(
            0.5, 0.963, case_subtitle(case), ha="center", va="top",
            fontsize=15.6, color="#333333",
        )
        fit_text_width(fig, t_title)
        fit_text_width(fig, t_sub)
        fig.tight_layout(rect=(0.005, 0.005, 0.995, 0.940), h_pad=1.2, w_pad=0.9)
        fname = f"{case['key']}_part{part_idx}.png"
        fig.savefig(OUT_DIR / fname, facecolor="white")
        plt.close(fig)
        figures.append({
            "part": part_idx,
            "title": part_title,
            "file": f"figures/case_curves/{fname}",
            "signals": keys,
            "first_idx": ORDER.index(keys[0]) + 1,
            "last_idx": ORDER.index(keys[-1]) + 1,
        })
    return figures


def plot_key_case(case: dict, data: pd.DataFrame, cfg: dict) -> list[dict]:
    """Draw one 5x2 figure with the ten key output signals of a case."""
    t = data["time_s"].to_numpy(dtype=float) / 3600.0
    x_span = float(t[-1] - t[0]) if len(t) else 24.0
    lim = limits_from(cfg)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = (len(KEY_SIGNALS) + 1) // 2
    fig, axes = plt.subplots(rows, 2, figsize=(12.8, 14.4), sharex=True)
    fig.patch.set_facecolor("white")
    for pos, key in enumerate(KEY_SIGNALS):
        idx = ORDER.index(key) + 1
        ax = axes[pos // 2, pos % 2]
        draw_panel(ax, data, t, key, idx, lim, x_span)
        if pos // 2 == rows - 1:
            ax.set_xlabel("时间 / h", fontsize=12.8, labelpad=2.0)
    for pos in range(len(KEY_SIGNALS)):
        axes[pos // 2, pos % 2].tick_params(labelbottom=(pos // 2 == rows - 1))
    t_title = fig.suptitle(
        f"{case['title']} 关键输出曲线", fontsize=21.0, fontweight="bold",
        y=0.997, va="top",
    )
    t_sub = fig.text(
        0.5, 0.970, case_subtitle(case), ha="center", va="top",
        fontsize=15.6, color="#333333",
    )
    fit_text_width(fig, t_title)
    fit_text_width(fig, t_sub)
    fig.tight_layout(rect=(0.005, 0.005, 0.995, 0.950), h_pad=1.35, w_pad=0.9)
    fname = f"{case['key']}_key.png"
    fig.savefig(OUT_DIR / fname, facecolor="white")
    plt.close(fig)
    idxs = [ORDER.index(key) + 1 for key in KEY_SIGNALS]
    return [{
        "part": 1,
        "title": "关键输出信号",
        "file": f"figures/case_curves/{fname}",
        "signals": list(KEY_SIGNALS),
        "signal_indices": idxs,
    }]


def collect_cases(cfg: dict) -> list[dict]:
    cases: list[dict] = []
    scenarios = [
        ("summer_clear", "夏季晴天", "参数化基准下的典型夏季晴天工况：高辐照、中等风速，重点考察午间富余与夜间缺电并存时的调度。"),
        ("summer_cloudy", "夏季多云", "参数化基准下的夏季多云工况：辐照存在云团凹陷、风速扰动较强，重点考察短时波动平抑。"),
        ("winter_gusty", "冬季阵风", "参数化基准下的冬季阵风工况：低辐照、强风，重点考察高出力时的并网上限弃电与储能充电。"),
        ("transition_variable", "过渡季高波动", "参数化基准下的过渡季高波动工况：风光资源变化快，重点考察滚动候选调度的跟随能力。"),
        ("extreme_cutout", "极端风机切出", "参数化基准下的极端风机切出工况：风速越过切出限值导致风电骤降，属于配置豁免场景，仅作安全边界记录。"),
    ]
    for key, title, desc in scenarios:
        df = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / f"{key}_timeseries.csv")
        case_cfg = cfg
        cases.append({
            "key": key, "group": "scenario", "title": title, "desc": desc,
            "source": f"results/acceptance/python/{key}_timeseries.csv",
            "samples": int(len(df)),
            "dt_s": float(np.median(np.diff(df["time_s"].to_numpy(dtype=float)))),
            "duration_h": float(len(df) * np.median(np.diff(df["time_s"].to_numpy(dtype=float))) / 3600.0),
            "config": case_cfg, "data": df,
        })
    df = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "python" / "annual_8760_timeseries.csv")
    cases.append({
        "key": "annual_8760", "group": "annual", "title": "8760 小时年度工况",
        "desc": "全年 8760 小时连续仿真（1 小时步长），覆盖四季风光资源、用水需求与海水温度的年周期变化，是年度指标与容量配比分析的基线案例。",
        "source": "results/acceptance/python/annual_8760_timeseries.csv",
        "samples": int(len(df)),
        "dt_s": float(np.median(np.diff(df["time_s"].to_numpy(dtype=float)))),
        "duration_h": float(len(df) * np.median(np.diff(df["time_s"].to_numpy(dtype=float))) / 3600.0),
        "config": cfg, "data": df,
    })

    mix_titles = {
        "mix_pv000": ("光伏占比 0%（全风电，1500 kW）", "总装机 1500 kW，光伏 0 kW、风电 1500 kW；用于考察无光伏时的年度运行边界。"),
        "mix_pv025": ("光伏占比 25%（375 kW PV + 1125 kW 风电）", "总装机 1500 kW，光伏占比 25%，对应光伏 375 kW、风电 1125 kW。"),
        "mix_pv040": ("光伏占比 40%（基线，600 kW PV + 900 kW 风电）", "总装机 1500 kW，光伏占比 40%，即基线配置（光伏 600 kW、风电 900 kW）。"),
        "mix_pv060": ("光伏占比 60%（900 kW PV + 600 kW 风电）", "总装机 1500 kW，光伏占比 60%，对应光伏 900 kW、风电 600 kW。"),
        "mix_pv075": ("光伏占比 75%（1125 kW PV + 375 kW 风电）", "总装机 1500 kW，光伏占比 75%，对应光伏 1125 kW、风电 375 kW。"),
        "mix_pv100": ("光伏占比 100%（全光伏，1500 kW）", "总装机 1500 kW，光伏 1500 kW、风电 0 kW；用于考察纯光伏工况的年度供能边界。"),
        "scale_1200": ("总装机 1200 kW（40:60，480 kW PV + 720 kW 风电）", "保持 40:60 风光配比，总装机降至 1200 kW，用于容量规模对照。"),
        "scale_1800": ("总装机 1800 kW（40:60，720 kW PV + 1080 kW 风电）", "保持 40:60 风光配比，总装机升至 1800 kW，用于容量规模对照。"),
    }
    for key, (title, desc) in mix_titles.items():
        df = pd.read_csv(PROJECT_ROOT / "results" / "acceptance" / "capacity_mix" / "python" / f"{key}_timeseries.csv")
        case_cfg = json.loads((PROJECT_ROOT / "results" / "acceptance" / "capacity_mix" / "configs" / f"{key}.json").read_text(encoding="utf-8"))
        cases.append({
            "key": key, "group": "mix", "title": title, "desc": desc,
            "source": f"results/acceptance/capacity_mix/python/{key}_timeseries.csv",
            "samples": int(len(df)),
            "dt_s": float(np.median(np.diff(df["time_s"].to_numpy(dtype=float)))),
            "duration_h": float(len(df) * np.median(np.diff(df["time_s"].to_numpy(dtype=float))) / 3600.0),
            "config": case_cfg, "data": df,
        })

    robust_titles = {
        "overcast_low_irradiance": ("连续低辐照（阴天）", "辐照降至基准 15%，风速降至 60%；基于夏季多云日输入。"),
        "calm_low_wind": ("小风/无风", "风速压至 0.5~4 m/s、辐照 90%；基于过渡季高波动日输入。"),
        "islanded_grid_outage": ("备用电源失联（离网）", "关闭备用电网、允许记录供水缺口；基于夏季晴天日输入。"),
        "islanded_low_re": ("离网叠加低辐照", "备用电源失联且辐照降至 15%；基于夏季多云日输入。"),
        "battery_aged_soh80": ("储能寿命末段（SOH=80%）", "初始 SOH 设为 0.80，按全年 8760 小时运行。"),
        "pv_string_outage_50pct": ("光伏 N-1（容量 50%）", "光伏容量由 600 kW 降至 300 kW；基于夏季晴天日输入。"),
        "wind_turbine_outage_33pct": ("风电 N-1（容量 2/3）", "风电容量由 900 kW 降至 600 kW；基于冬季阵风日输入。"),
        "bess_derated_50pct": ("储能 N-1（容量与功率 50%）", "储能由 1200 kWh/400 kW 降至 600 kWh/200 kW；基于过渡季高波动日输入。"),
    }
    ROBUST_DIR.mkdir(parents=True, exist_ok=True)
    for spec in robustness_cases(cfg):
        key = spec["name"]
        title, desc = robust_titles[key]
        case_cfg = deep_update(cfg, spec["overrides"])
        df = simulate_case(spec["inputs"], case_cfg)
        csv_path = ROBUST_DIR / f"{key}_timeseries.csv"
        df.to_csv(csv_path, index=False)
        cases.append({
            "key": key, "group": "robust", "title": title, "desc": desc,
            "source": f"results/acceptance/robustness/{key}_timeseries.csv",
            "samples": int(len(df)),
            "dt_s": float(np.median(np.diff(df["time_s"].to_numpy(dtype=float)))),
            "duration_h": float(len(df) * np.median(np.diff(df["time_s"].to_numpy(dtype=float))) / 3600.0),
            "config": case_cfg, "data": df,
        })
    for case in cases:
        data = case["data"]
        assert set(data.columns) == {"time_s", *ORDER} and len(data.columns) == 31, case["key"]
    return cases


def tex_escape_code(text: str) -> str:
    return r"\code{" + text + "}"



def tex_plain(text: str) -> str:
    """Escape plain text for LaTeX (titles, captions, table cells)."""
    return (text.replace("\\", r"\textbackslash{}")
                .replace("%", r"\%")
                .replace("&", r"\&")
                .replace("#", r"\#")
                .replace("_", r"\_"))


def tex_path(path: str, width: int = 16) -> str:
    """Breakable \\code{} rendering of a long path (split at / and _)."""
    chunks: list[str] = []
    current = ""
    for ch in path:
        current += ch
        if ch in "/_" and len(current) >= 6:
            chunks.append(current)
            current = ""
        elif len(current) >= width:
            chunks.append(current)
            current = ""
    if current:
        chunks.append(current)
    return r"\path{" + path + "}"


def build_tex_full(cases: list[dict]) -> str:
    """Emit each case as one subsection with its four figures, grouped by group."""
    lines: list[str] = []
    add = lines.append
    add("% Auto-generated by generate_case_signal_figures.py. Do not edit by hand.")
    add(r"\chapter{各测试案例全部输出数据曲线}\label{app:case-curves}")
    add("")
    add(r"本章按测试案例分组，完整给出 acceptance-3.0.0 全部 22 个测试案例的 \textbf{30 个输出信号}时序曲线，"
        r"不作抽稀、不合并信号、不以代表性曲线替代。所有曲线均由对应案例的时序 CSV 直接绘制（Python 主链路输出），"
        r"其中鲁棒性与 N-1 工况的逐点时序由同一模型重新仿真并固化保存。每个面板保留信号编号、字段名、中文名称、"
        r"纵轴量纲与图例；横轴为仿真时间，参考线（定值、上下限或设计点）仅在落入当前显示范围时绘出。"
        r"各案例的 30 个信号固定分为四组：新能源与并网调度（信号 01--08）、RO/储能与电状态（09--16）、"
        r"产水/储罐与水处理（17--24）、工艺参数/平衡校核与目标（25--30）。"
        r"各案例索引表中的数据文件路径均相对 \code{results/acceptance/} 目录；图内副标题仅标注时序文件名，完整相对路径见表内与各小节正文。")
    add("")
    group_order = ["scenario", "annual", "mix", "robust"]
    intro = {
        "scenario": r"以下五类为验收基线的 24 小时典型与极端场景，采样间隔 300~s。各案例的验收判定与指标汇总见第10章。",
        "annual": r"以下为 8760 小时年度基准工况，采样间隔 3600~s。年度指标与月度分析见第11章。",
        "mix": r"以下八组为新能源容量配比与总容量对照工况，均为年度 8760 小时仿真，采样间隔 3600~s；"
               r"配比扫描固定总装机 1500~kW，容量对照保持 40:60 配比。指标与结论见第15.4节。",
        "robust": r"以下八组为鲁棒性与 N-1 扩展工况（离网与低辐照/小风、储能老化、设备降容），"
                  r"其中日工况采样间隔 300~s、年度工况为 3600~s。指标与结论见第15.3节。",
    }
    for group in group_order:
        subset = [c for c in cases if c["group"] == group]
        add(r"\section{" + GROUP_TITLES[group] + r"}\label{app:case-curves-" + group + "}")
        add(intro[group])
        add("")
        add(r"{\footnotesize\setlength{\tabcolsep}{3pt}")
        add(r"\begin{longtable}{p{3.9cm}p{1.2cm}p{1.2cm}p{1.2cm}p{7.5cm}}")
        add(r"\caption{" + GROUP_TITLES[group] + r"的案例索引与数据来源}\\")
        add(r"\toprule 案例 & 样本点 & 步长/s & 时长/h & 数据文件\\ \midrule \endfirsthead")
        add(r"\toprule 案例 & 样本点 & 步长/s & 时长/h & 数据文件\\ \midrule \endhead")
        for c in subset:
            add(f"{tex_plain(c['title'])} & {c['samples']} & {c['dt_s']:.0f} & {c['duration_h']:.0f} & "
                + tex_path(c["source"].replace("results/acceptance/", "")) + r"\\")
        add(r"\bottomrule")
        add(r"\end{longtable}}")
        add("")
        for c in subset:
            add(r"\subsection{" + tex_plain(c["title"]) + r"}\label{app:case-" + c["key"] + "}")
            add(tex_plain(c["desc"]))
            add(f"数据源为{tex_path(c['source'])}，共 {c['samples']} 个采样点，采样间隔 {c['dt_s']:.0f}~s，"
                f"覆盖时长 {c['duration_h']:.0f}~h。全部 30 个输出曲线按四组信号给出，"
                f"见图~\\ref{{fig:case-{c['key']}-1}}--\\ref{{fig:case-{c['key']}-4}}。")
            add("")
            for fig_meta in c["figures"]:
                part = fig_meta["part"]
                add(r"\begin{figure}[htbp]")
                add(r"\centering")
                add(r"\includegraphics[width=\textwidth,height=0.62\textheight,keepaspectratio]{../" + fig_meta["file"] + "}")
                add(r"\caption{" + tex_plain(c["title"]) + f"全部输出曲线（{part}/4）：" + fig_meta["title"]
                    + f"，信号 {fig_meta['first_idx']:02d}--{fig_meta['last_idx']:02d}。}}")
                add(r"\label{fig:case-" + c["key"] + f"-{part}" + "}")
                add(r"\end{figure}")
                add("")
    return "\n".join(lines) + "\n"


def build_tex_key(cases: list[dict]) -> str:
    """Emit the compact Appendix F: one key-signal figure per case."""
    lines: list[str] = []
    add = lines.append
    groups_order = ["scenario", "annual", "mix", "robust"]
    add("% Auto-generated by generate_case_signal_figures.py. Do not edit by hand.")
    add(r"\chapter{各测试案例关键输出数据曲线}\label{app:case-curves}")
    add("")
    add(r"为便于直观核对各测试案例的能量与水量平衡，本章按案例分组给出 acceptance-3.0.0 全部 22 个测试案例的"
        r"\textbf{关键输出曲线}：每个案例 1 幅图、10 个关键信号，即光伏出力、风电出力、新能源并网利用功率、"
        r"母线弃电功率、备用电网功率、优化 RO 功率、储能功率、下一时刻 SOC、下一时刻储罐水量和供水缺口。"
        r"其余 20 个过程与校核信号（预测、并网上限弃电细分、储能损耗与 SOH、吞吐电量、产水流量与水质、"
        r"压力、回收率、单位电耗 SEC、平衡残差与目标值等）不逐一作图，其逐点数据完整保存在各案例对应的"
        r"时序 CSV 中，信号定义见附录 B。所有曲线均由对应案例的时序 CSV 直接绘制（Python 主链路输出），"
        r"其中鲁棒性与 N-1 工况的逐点时序由同一模型重新仿真并固化保存。每个面板保留信号编号、字段名、"
        r"中文名称、纵轴量纲与图例；横轴为仿真时间，参考线（定值、上下限或设计点）仅在落入当前显示范围时绘出。"
        r"各案例索引表中的数据文件路径均相对 \code{results/acceptance/} 目录；图内副标题仅标注时序文件名。")
    add("")
    intro = {
        "scenario": r"以下五类为验收基线的 24 小时典型与极端场景，采样间隔 300~s。各案例的验收判定与指标汇总见第10章。",
        "annual": r"以下为 8760 小时年度基准工况，采样间隔 3600~s。年度指标与月度分析见第11章。",
        "mix": r"以下八组为新能源容量配比与总容量对照工况，均为年度 8760 小时仿真，采样间隔 3600~s；"
               r"配比扫描固定总装机 1500~kW，容量对照保持 40:60 配比。指标与结论见第15.4节。",
        "robust": r"以下八组为鲁棒性与 N-1 扩展工况（离网与低辐照/小风、储能老化、设备降容），"
                  r"其中日工况采样间隔 300~s、年度工况为 3600~s。指标与结论见第15.3节。",
    }
    sig_list = "、".join(f"{ORDER.index(k) + 1:02d}" for k in KEY_SIGNALS)
    for group in groups_order:
        subset = [c for c in cases if c["group"] == group]
        add(r"\section{" + GROUP_TITLES[group] + r"}\label{app:case-curves-" + group + "}")
        add(intro[group])
        add("")
        add(r"{\footnotesize\setlength{\tabcolsep}{3pt}")
        add(r"\begin{longtable}{p{3.9cm}p{1.2cm}p{1.2cm}p{1.2cm}p{7.5cm}}")
        add(r"\caption{" + GROUP_TITLES[group] + r"的案例索引与数据来源}\\")
        add(r"\toprule 案例 & 样本点 & 步长/s & 时长/h & 数据文件\\ \midrule \endfirsthead")
        add(r"\toprule 案例 & 样本点 & 步长/s & 时长/h & 数据文件\\ \midrule \endhead")
        for c in subset:
            add(f"{tex_plain(c['title'])} & {c['samples']} & {c['dt_s']:.0f} & {c['duration_h']:.0f} & "
                + tex_path(c["source"].replace("results/acceptance/", "")) + r"\\")
        add(r"\bottomrule")
        add(r"\end{longtable}}")
        add("")
        for c in subset:
            add(r"\subsection{" + tex_plain(c["title"]) + r"}\label{app:case-" + c["key"] + "}")
            add(tex_plain(c["desc"]))
            add(f"数据源为{tex_path(c['source'])}，共 {c['samples']} 个采样点，采样间隔 {c['dt_s']:.0f}~s，"
                f"覆盖时长 {c['duration_h']:.0f}~h。关键输出曲线见图~\\ref{{fig:case-{c['key']}}}，"
                f"全量 30 个输出信号的逐点数据见该 CSV 文件。")
            add("")
            add(r"\begin{figure}[htbp]")
            add(r"\centering")
            add(r"\includegraphics[width=\textwidth,height=0.80\textheight,keepaspectratio]{../figures/case_curves/"
                + c["key"] + r"_key.png}")
            add(r"\caption{" + tex_plain(c["title"]) + r"关键输出曲线：信号 " + sig_list + "。}")
            add(r"\label{fig:case-" + c["key"] + "}")
            add(r"\end{figure}")
            add("")
    return "\n".join(lines) + "\n"


def main() -> int:
    full_mode = "--all" in sys.argv[1:]
    cfg = load_config()
    cases = collect_cases(cfg)
    manifest_cases = []
    for i, case in enumerate(cases):
        if full_mode:
            figures = plot_case(case, case["data"], case["config"])
        else:
            figures = plot_key_case(case, case["data"], case["config"])
        case["figures"] = figures
        manifest_cases.append({
            "key": case["key"], "group": case["group"], "title": case["title"],
            "desc": case["desc"], "source": case["source"], "samples": case["samples"],
            "dt_s": case["dt_s"], "duration_h": case["duration_h"], "figures": figures,
        })
        print(f"[{i + 1:02d}/{len(cases)}] {case['key']} -> {len(figures)} figures", flush=True)
    if full_mode:
        tex = build_tex_full(cases)
        stale = OUT_DIR.glob("*_key.png")
    else:
        tex = build_tex_key(cases)
        stale = OUT_DIR.glob("*_part[1-4].png")
    for old in stale:
        old.unlink()
    TEX_PATH.write_text(tex, encoding="utf-8")
    meta = {
        "schema_version": "1.0",
        "mode": "all" if full_mode else "key",
        "signal_order": ORDER,
        "key_signals": KEY_SIGNALS,
        "signals": {k: {"cn": v[0], "ylabel": v[1]} for k, v in SIGNALS.items()},
        "cases": manifest_cases,
    }
    if full_mode:
        meta["parts"] = [{"part": i + 1, "title": t, "signals": s} for i, (t, s) in enumerate(PARTS)]
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"cases={len(cases)} figures={sum(len(c['figures']) for c in manifest_cases)} mode={meta['mode']}")
    print(f"tex={TEX_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
