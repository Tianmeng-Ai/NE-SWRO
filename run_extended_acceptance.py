#!/usr/bin/env python3
"""Run extended (non-gating) evidence analyses: characteristics, forecast, robustness, economics."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from acceptance.characteristics import summarize_dataset
from acceptance.config import PROJECT_ROOT, canonical_config_hash, load_config
from acceptance.economics import evaluate_economics
from acceptance.forecast import evaluate_forecast, forecast_error_sensitivity
from acceptance.robustness import monte_carlo, run_robustness, weight_sensitivity
from acceptance.scenarios import SCENARIOS


def main() -> int:
    cfg = load_config()
    data_dir = PROJECT_ROOT / "data" / "acceptance"
    out_dir = PROJECT_ROOT / "results" / "acceptance"
    out_dir.mkdir(parents=True, exist_ok=True)
    datasets = {name: pd.read_csv(data_dir / f"{name}.csv") for name in SCENARIOS}
    datasets["annual_8760"] = pd.read_csv(data_dir / "annual_8760.csv")
    stamp = {"schema_version": "1.0", "generated_at_utc": datetime.now(timezone.utc).isoformat(),
             "algorithm_version": cfg["algorithm_version"], "config_sha256": canonical_config_hash(cfg)}

    characteristics = {
        **stamp,
        "data_status": "parameterized_benchmark_pending_Q4",
        "external_data_adapter": "acceptance.characteristics.characterize_file / validate_input_frame",
        "datasets": {name: summarize_dataset(name, frame, cfg) for name, frame in datasets.items()},
    }
    (out_dir / "renewable_load_characteristics.json").write_text(json.dumps(characteristics, ensure_ascii=False, indent=2), encoding="utf-8")

    forecast = {
        **stamp,
        "datasets": {name: evaluate_forecast(frame, cfg) for name, frame in datasets.items()},
        "error_sensitivity": forecast_error_sensitivity(cfg, datasets),
    }
    (out_dir / "forecast_evaluation.json").write_text(json.dumps(forecast, ensure_ascii=False, indent=2), encoding="utf-8")

    robustness = {
        **stamp,
        **run_robustness(cfg),
        "monte_carlo": monte_carlo(cfg, samples=30),
        "weight_sensitivity": weight_sensitivity(cfg),
    }
    (out_dir / "robustness_summary.json").write_text(json.dumps(robustness, ensure_ascii=False, indent=2), encoding="utf-8")

    py_summary = json.loads((PROJECT_ROOT / "results" / "acceptance" / "python" / "python_acceptance_summary.json").read_text(encoding="utf-8"))
    economics = {
        **stamp,
        "cases": {item["scenario"]: evaluate_economics(item["metrics"], cfg) for item in py_summary["scenario_summaries"]},
        "annual_8760": evaluate_economics(py_summary["annual_summary"]["metrics"], cfg),
    }
    (out_dir / "economics_summary.json").write_text(json.dumps(economics, ensure_ascii=False, indent=2), encoding="utf-8")
    print("extended analyses written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
