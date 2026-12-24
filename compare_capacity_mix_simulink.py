#!/usr/bin/env python3
"""Compare Python and Simulink time series for the capacity-mix / capacity-scale cases."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from acceptance.config import PROJECT_ROOT, load_config
from acceptance.metrics import evaluate_case

SIGNALS = [
    "p_pv_kw", "p_wind_kw", "p_re_available_kw", "p_re_kw", "p_export_curtail_kw",
    "p_ro_baseline_kw", "p_ro_kw", "p_bess_kw", "p_curtail_kw", "p_grid_kw",
    "soc_next", "tank_next_m3", "permeate_m3_h", "sec_kwh_m3", "permeate_tds_mg_l",
    "forecast_kw", "power_balance_residual_kw", "pressure_bar", "recovery", "objective",
    "water_shortage_m3", "p_bess_loss_kw", "p_bess_aux_kw", "soh_next", "throughput_next_kwh",
]

METRIC_KEYS = [
    "grid_energy_share", "renewable_utilization", "curtailment_kwh",
    "cv_suppression", "ramp_suppression", "water_production_m3",
    "battery_throughput_kwh", "battery_soh_end", "tank_min_m3", "grid_energy_kwh",
]


def main() -> int:
    base_cfg = load_config()
    tolerance = base_cfg["acceptance"]["cross_platform_tolerance"]
    mix_dir = PROJECT_ROOT / "results" / "acceptance" / "capacity_mix"
    summary = json.loads((mix_dir / "capacity_mix_summary.json").read_text(encoding="utf-8"))
    py_dir = mix_dir / "python"
    sl_dir = mix_dir / "simulink"

    comparisons = []
    for item in summary["cases"]:
        name = item["name"]
        py_path = py_dir / f"{name}_timeseries.csv"
        sl_path = sl_dir / f"{name}_timeseries.csv"
        if not sl_path.exists():
            comparisons.append({"case": name, "status": "MISSING", "reason": str(sl_path)})
            continue
        py = pd.read_csv(py_path)
        sl = pd.read_csv(sl_path)
        if len(py) != len(sl):
            comparisons.append({
                "case": name, "status": "FAIL", "reason": "row_count_mismatch",
                "python_rows": len(py), "simulink_rows": len(sl),
            })
            continue
        diffs = {sig: float(np.max(np.abs(py[sig].to_numpy() - sl[sig].to_numpy()))) for sig in SIGNALS}
        max_signal_diff = max(diffs.values())
        case_cfg = json.loads((mix_dir / "configs" / f"{name}.json").read_text(encoding="utf-8"))
        sl_eval = evaluate_case(sl, case_cfg, name)
        sl_metrics = sl_eval["metrics"]
        py_metrics = item["metrics"]
        metric_diffs = {}
        for key in METRIC_KEYS:
            value = sl_metrics[key]
            ref = py_metrics[key]
            denom = max(1.0, abs(ref)) if key not in ("grid_energy_share", "renewable_utilization", "cv_suppression", "ramp_suppression", "battery_soh_end") else 1.0
            metric_diffs[key] = abs(value - ref) / denom
        max_metric_diff = max(metric_diffs.values())
        passed = max_signal_diff <= tolerance and max_metric_diff <= 1e-6
        comparisons.append({
            "case": name,
            "status": "PASS" if passed else "FAIL",
            "rows": len(py),
            "tolerance": tolerance,
            "maximum_absolute_difference": max_signal_diff,
            "signal_maximum_absolute_differences": diffs,
            "maximum_normalized_metric_difference": max_metric_diff,
            "metric_normalized_differences": metric_diffs,
            "simulink_hard_constraints_pass": bool(sl_eval["status"] == "PASS" or all(
                v for k, v in sl_eval["checks"].items() if k != "grid_energy_share"
            )),
            "simulink_metrics": {k: sl_metrics[k] for k in METRIC_KEYS},
        })
        print(f"{name:<12} {comparisons[-1]['status']} rows={len(py)} max_abs={max_signal_diff:.3e} max_metric={max_metric_diff:.3e}")

    valid = [c for c in comparisons if c.get("rows")]
    result = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "algorithm_version": base_cfg["algorithm_version"],
        "tolerance": tolerance,
        "signal_count": len(SIGNALS),
        "overall_status": "PASS" if comparisons and all(c["status"] == "PASS" for c in comparisons) else "FAIL",
        "case_count": len(comparisons),
        "maximum_absolute_difference_all_cases": max((c["maximum_absolute_difference"] for c in valid), default=None),
        "maximum_normalized_metric_difference_all_cases": max(
            (c["maximum_normalized_metric_difference"] for c in valid), default=None
        ),
        "comparisons": comparisons,
    }
    out_path = mix_dir / "capacity_mix_simulink_comparison.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"overall {result['overall_status']} max_all={result['maximum_absolute_difference_all_cases']} -> {out_path}")
    return 0 if result["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
