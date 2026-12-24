#!/usr/bin/env python3
"""Compare Python and Simulink point-by-point and issue a platform verdict."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from acceptance.config import PROJECT_ROOT, load_config
from acceptance.metrics import evaluate_case
from acceptance.scenarios import SCENARIOS


SIGNALS = [
    "p_pv_kw", "p_wind_kw", "p_re_available_kw", "p_re_kw", "p_export_curtail_kw",
    "p_ro_baseline_kw", "p_ro_kw", "p_bess_kw", "p_curtail_kw", "p_grid_kw",
    "soc_next", "tank_next_m3", "permeate_m3_h", "sec_kwh_m3", "permeate_tds_mg_l",
    "forecast_kw", "power_balance_residual_kw", "pressure_bar", "recovery", "objective",
    "water_shortage_m3", "p_bess_loss_kw", "p_bess_aux_kw", "soh_next", "throughput_next_kwh",
]


def main() -> int:
    cfg = load_config()
    py_dir = PROJECT_ROOT / "results" / "acceptance" / "python"
    sl_dir = PROJECT_ROOT / "results" / "acceptance" / "simulink"
    comparisons = []
    tolerance = cfg["acceptance"]["cross_platform_tolerance"]

    for scenario in list(SCENARIOS) + ["annual_8760"]:
        py = pd.read_csv(py_dir / f"{scenario}_timeseries.csv")
        sl = pd.read_csv(sl_dir / f"{scenario}_timeseries.csv")
        if len(py) != len(sl):
            comparisons.append({"scenario": scenario, "status": "FAIL", "reason": "row_count_mismatch", "python_rows": len(py), "simulink_rows": len(sl)})
            continue
        diffs = {signal: float(np.max(np.abs(py[signal].to_numpy() - sl[signal].to_numpy()))) for signal in SIGNALS}
        max_diff = max(diffs.values())
        sl_metrics = evaluate_case(sl, cfg, scenario)
        status = "PASS" if max_diff <= tolerance and sl_metrics["status"] == "PASS" else "FAIL"
        comparisons.append({
            "scenario": scenario,
            "status": status,
            "maximum_absolute_difference": max_diff,
            "signal_maximum_absolute_differences": diffs,
            "simulink_acceptance": sl_metrics,
        })
        print(f"{scenario}: {status} max_abs_diff={max_diff:.3e}")

    summary = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tolerance": tolerance,
        "comparisons": comparisons,
        "overall_status": "PASS" if all(item["status"] == "PASS" for item in comparisons) else "FAIL",
    }
    output = PROJECT_ROOT / "results" / "acceptance" / "cross_platform_summary.json"
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"overall: {summary['overall_status']}")
    return 0 if summary["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
