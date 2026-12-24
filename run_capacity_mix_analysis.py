#!/usr/bin/env python3
"""Run the non-gating renewable capacity-mix / capacity-scale annual sensitivity."""

from __future__ import annotations

import json

import pandas as pd

from acceptance.capacity_mix import run_capacity_mix
from acceptance.config import PROJECT_ROOT, load_config


def main() -> int:
    cfg = load_config()
    out_dir = PROJECT_ROOT / "results" / "acceptance" / "capacity_mix"
    configs_dir = out_dir / "configs"
    py_dir = out_dir / "python"
    configs_dir.mkdir(parents=True, exist_ok=True)
    py_dir.mkdir(parents=True, exist_ok=True)

    annual = pd.read_csv(PROJECT_ROOT / "data" / "acceptance" / "annual_8760.csv")
    summary, configs, timeseries = run_capacity_mix(cfg, annual)

    for name, case_cfg in configs.items():
        (configs_dir / f"{name}.json").write_text(
            json.dumps(case_cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        timeseries[name].to_csv(py_dir / f"{name}_timeseries.csv", index=False)

    out_path = out_dir / "capacity_mix_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    header = f"{'case':<16}{'PV kW':>7}{'Wind kW':>8}{'Grid%':>8}{'Util%':>8}{'Curt MWh':>10}{'CV%':>8}{'Ramp%':>8}{'Water km3':>10}{'SOH':>8}  checks"
    print(header)
    for item in summary["cases"]:
        m = item["metrics"]
        print(
            f"{item['name']:<16}{item['pv_kw']:>7.0f}{item['wind_kw']:>8.0f}"
            f"{m['grid_energy_share'] * 100:>8.2f}{m['renewable_utilization'] * 100:>8.2f}"
            f"{m['curtailment_kwh'] / 1000:>10.1f}{m['cv_suppression'] * 100:>8.2f}"
            f"{m['ramp_suppression'] * 100:>8.2f}{m['water_production_m3'] / 1000:>10.1f}"
            f"{m['battery_soh_end']:>8.5f}  hard={item['hard_constraints_pass']} grid15={item['grid_share_check']}"
            + (" allow_shortage" if item["allow_shortage"] else "")
        )
    print(f"written: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
