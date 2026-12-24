"""Renewable capacity-mix and capacity-scale sensitivity study (non-gating).

The baseline acceptance configuration fixes PV at 600 kW and wind at 900 kW
(1500 kW total, 40%:60%).  This module keeps every other setting unchanged and
sweeps the PV:wind capacity split at constant 1500 kW total, then varies the
total capacity at the baseline 40:60 split.  All runs use the same annual
8760-hour input, dispatch controller and acceptance criteria; the results are
reported as extended sensitivity evidence and do not alter the baseline gating
status.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .config import canonical_config_hash
from .metrics import evaluate_case
from .model import simulate_case

MIX_SHARES = (0.0, 0.25, 0.40, 0.60, 0.75, 1.0)
SCALE_FACTORS = (0.8, 1.0, 1.2)
SEASON_MONTHS = {"summer": (6, 7, 8), "winter": (12, 1, 2)}

_METRIC_KEYS = (
    "cv_baseline",
    "cv_optimized",
    "cv_suppression",
    "ramp_rms_baseline_kw",
    "ramp_rms_optimized_kw",
    "ramp_suppression",
    "renewable_available_energy_kwh",
    "renewable_usable_energy_kwh",
    "ro_energy_kwh",
    "grid_energy_kwh",
    "grid_energy_share",
    "bus_curtailment_kwh",
    "export_limit_curtailment_kwh",
    "curtailment_kwh",
    "curtailment_ratio",
    "renewable_utilization",
    "water_production_m3",
    "mean_sec_kwh_m3",
    "battery_loss_kwh",
    "battery_auxiliary_kwh",
    "battery_throughput_kwh",
    "battery_equivalent_cycles",
    "battery_soh_end",
    "unserved_energy_kwh",
    "water_shortage_volume_m3",
    "tank_min_m3",
    "soc_min",
    "soc_max",
    "max_power_balance_residual_kw",
    "renewable_headroom_over_export_limit_kw",
    "electrical_screening",
)


def capacity_mix_cases(cfg: dict) -> list[dict]:
    """Return the unique cases: six mix splits at base total + two scale cases."""
    base_pv = float(cfg["pv"]["capacity_kw"])
    base_wind = float(cfg["wind"]["capacity_kw"])
    total = base_pv + base_wind
    share0 = base_pv / total
    cases: list[dict] = []
    for share in MIX_SHARES:
        pv_kw = round(total * share, 6)
        wind_kw = round(total - pv_kw, 6)
        pct = int(round(share * 100))
        cases.append({
            "name": f"mix_pv{pct:03d}",
            "label": f"PV {pct}% : Wind {100 - pct}%",
            "group": "mix",
            "pv_kw": pv_kw,
            "wind_kw": wind_kw,
            "total_kw": total,
            "pv_share": share,
            "inverter_rated_kw": pv_kw,
            "description": f"总装机{total:.0f} kW固定，光伏占比{pct}%（PV {pv_kw:.0f} kW + 风电 {wind_kw:.0f} kW）",
            "baseline": abs(share - share0) < 1e-9,
        })
    for factor in SCALE_FACTORS:
        if abs(factor - 1.0) < 1e-9:
            continue  # identical to the baseline mix case
        total_s = round(total * factor, 6)
        pv_kw = round(total_s * share0, 6)
        wind_kw = round(total_s - pv_kw, 6)
        cases.append({
            "name": f"scale_{int(round(total_s))}",
            "label": f"{int(round(total_s))} kW ({int(round(share0 * 100))}:{100 - int(round(share0 * 100))})",
            "group": "scale",
            "pv_kw": pv_kw,
            "wind_kw": wind_kw,
            "total_kw": total_s,
            "pv_share": share0,
            "inverter_rated_kw": pv_kw,
            "description": f"总装机{total_s:.0f} kW，光伏{share0 * 100:.0f}%（PV {pv_kw:.0f} kW + 风电 {wind_kw:.0f} kW）",
            "baseline": False,
        })
    return cases


def case_config(cfg: dict, case: dict) -> dict:
    """Apply the case's PV/wind capacities; inverter rating follows PV 1:1."""
    candidate = copy.deepcopy(cfg)
    candidate["pv"]["capacity_kw"] = float(case["pv_kw"])
    candidate["pv"]["inverter_rated_kw"] = float(case["inverter_rated_kw"])
    candidate["wind"]["capacity_kw"] = float(case["wind_kw"])
    return candidate


def _monthly_and_seasonal(results: pd.DataFrame) -> tuple[list[dict], dict]:
    if len(results) != 8760:
        raise ValueError(f"annual series must have 8760 hourly rows, got {len(results)}")
    frame = results.copy()
    frame.index = pd.date_range("2025-01-01", periods=len(frame), freq="h")
    rows: list[dict] = []
    for month, group in frame.groupby(frame.index.month):
        re_available = float(group["p_re_available_kw"].sum() / 1000.0)
        re_usable = float(group["p_re_kw"].sum() / 1000.0)
        bus_curtail = float(group["p_curtail_kw"].sum() / 1000.0)
        export_curtail = float(group["p_export_curtail_kw"].sum() / 1000.0)
        curtail = bus_curtail + export_curtail
        grid = float(group["p_grid_kw"].sum() / 1000.0)
        ro = float(group["p_ro_kw"].sum() / 1000.0)
        rows.append({
            "month": int(month),
            "renewable_available_mwh": re_available,
            "renewable_usable_mwh": re_usable,
            "bus_curtailment_mwh": bus_curtail,
            "export_curtailment_mwh": export_curtail,
            "curtailment_mwh": curtail,
            "grid_mwh": grid,
            "ro_mwh": ro,
            "grid_share": grid / max(ro, 1e-12),
            "utilization": 1.0 - curtail / max(re_available, 1e-12),
            "water_m3": float(group["permeate_m3_h"].sum()),
        })
    seasonal: dict = {}
    for season, months in SEASON_MONTHS.items():
        sub = [row for row in rows if row["month"] in months]
        re_available = sum(r["renewable_available_mwh"] for r in sub)
        curtail = sum(r["curtailment_mwh"] for r in sub)
        grid = sum(r["grid_mwh"] for r in sub)
        ro = sum(r["ro_mwh"] for r in sub)
        seasonal[season] = {
            "months": list(months),
            "renewable_available_mwh": re_available,
            "curtailment_mwh": curtail,
            "grid_mwh": grid,
            "ro_mwh": ro,
            "grid_share": grid / max(ro, 1e-12),
            "utilization": 1.0 - curtail / max(re_available, 1e-12),
        }
    return rows, seasonal


def _summarize(case: dict, results: pd.DataFrame, candidate: dict, allow_shortage: bool) -> dict:
    summary = evaluate_case(results, candidate, case["name"], apply_grid_share_check=True)
    m = summary["metrics"]
    checks = summary["checks"]
    hard_checks = {k: v for k, v in checks.items() if k != "grid_energy_share"}
    dt_h = float(np.median(np.diff(results["time_s"].to_numpy()))) / 3600.0
    monthly, seasonal = _monthly_and_seasonal(results)
    metrics = {key: m[key] for key in _METRIC_KEYS}
    metrics["water_spill_m3"] = float(results["water_spill_m3"].sum() * dt_h)
    metrics["pv_capacity_factor"] = (
        float(results["p_pv_kw"].mean() / case["pv_kw"]) if case["pv_kw"] > 0 else None
    )
    metrics["wind_capacity_factor"] = (
        float(results["p_wind_kw"].mean() / case["wind_kw"]) if case["wind_kw"] > 0 else None
    )
    return {
        "name": case["name"],
        "label": case["label"],
        "description": case["description"],
        "group": case["group"],
        "baseline": case["baseline"],
        "pv_kw": case["pv_kw"],
        "wind_kw": case["wind_kw"],
        "total_kw": case["total_kw"],
        "inverter_rated_kw": case["inverter_rated_kw"],
        "pv_share": case["pv_share"],
        "gating": False,
        "allow_shortage": allow_shortage,
        "shortage_hours": float((results["water_shortage_m3"].to_numpy() > 1e-9).sum() * dt_h),
        "hard_constraints_pass": bool(all(hard_checks.values())),
        "failed_hard_constraints": [k for k, v in hard_checks.items() if not v],
        "grid_share_check": bool(checks["grid_energy_share"]),
        "all_checks_pass": bool(summary["status"] == "PASS"),
        "checks": checks,
        "metrics": metrics,
        "monthly": monthly,
        "seasonal": seasonal,
    }


def run_capacity_mix(cfg: dict, annual_inputs: pd.DataFrame) -> tuple[dict, dict[str, dict], dict[str, pd.DataFrame]]:
    cases = capacity_mix_cases(cfg)
    summaries: list[dict] = []
    configs: dict[str, dict] = {}
    timeseries: dict[str, pd.DataFrame] = {}
    for case in cases:
        candidate = case_config(cfg, case)
        allow_shortage = False
        try:
            results = simulate_case(annual_inputs, candidate)
        except RuntimeError:
            allow_shortage = True
            candidate["allow_shortage"] = True
            results = simulate_case(annual_inputs, candidate)
        configs[case["name"]] = candidate
        timeseries[case["name"]] = results
        summaries.append(_summarize(case, results, candidate, allow_shortage))

    baseline_pv = float(cfg["pv"]["capacity_kw"])
    baseline_wind = float(cfg["wind"]["capacity_kw"])
    total = baseline_pv + baseline_wind
    summary = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "algorithm_version": cfg["algorithm_version"],
        "config_sha256": canonical_config_hash(cfg),
        "gating": False,
        "scope": (
            "年度8760小时非门控扩展敏感性分析。配比扫描保持总装机1500 kW、PCC并网上限、"
            "备用电网420 kW、储能与RO配置不变；光伏逆变器额定功率随光伏容量按1:1调整；"
            "容量对照在基线40:60配比下缩放总装机。"
        ),
        "baseline": {
            "case": next(c["name"] for c in cases if c["baseline"]),
            "pv_kw": baseline_pv,
            "wind_kw": baseline_wind,
            "total_kw": total,
            "pv_share": baseline_pv / total,
        },
        "case_order": [c["name"] for c in cases],
        "cases": summaries,
    }
    return summary, configs, timeseries
