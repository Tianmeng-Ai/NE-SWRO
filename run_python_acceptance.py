#!/usr/bin/env python3
"""Generate data, run the Python reference model, and write acceptance evidence."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from acceptance.config import PROJECT_ROOT, canonical_config_hash, load_config
from acceptance.metrics import evaluate_case
from acceptance.model import simulate_case
from acceptance.scenarios import SCENARIOS, write_all


def main() -> int:
    cfg = load_config()
    write_all()
    data_dir = PROJECT_ROOT / "data" / "acceptance"
    result_dir = PROJECT_ROOT / "results" / "acceptance" / "python"
    result_dir.mkdir(parents=True, exist_ok=True)
    summaries = []

    for name in SCENARIOS:
        input_path = data_dir / f"{name}.csv"
        inputs = pd.read_csv(input_path)
        results = simulate_case(inputs, cfg)
        results_path = result_dir / f"{name}_timeseries.csv"
        results.to_csv(results_path, index=False, float_format="%.10f")
        summary = evaluate_case(results, cfg, name)
        summary["input_sha256"] = hashlib.sha256(input_path.read_bytes()).hexdigest()
        summary["result_sha256"] = hashlib.sha256(results_path.read_bytes()).hexdigest()
        summaries.append(summary)
        print(f"{name}: {summary['status']} CV={summary['metrics']['cv_suppression']:.2%} RAMP={summary['metrics']['ramp_suppression']:.2%}")

    annual_input = pd.read_csv(data_dir / "annual_8760.csv")
    annual_results = simulate_case(annual_input, cfg)
    annual_path = result_dir / "annual_8760_timeseries.csv"
    annual_results.to_csv(annual_path, index=False, float_format="%.10f")
    annual_summary = evaluate_case(annual_results, cfg, "annual_8760")

    overall = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "algorithm_version": cfg["algorithm_version"],
        "config_sha256": canonical_config_hash(cfg),
        "evidence_level": "CONDITIONAL",
        "evidence_note": "Software acceptance uses parameterized benchmark data; replace with project measured data for final engineering application. Provisional electrical-screening parameters and economic factors remain pending Q1/Q4/Q6/Q7 confirmation.",
        "scenario_summaries": summaries,
        "annual_summary": annual_summary,
        "overall_status": "PASS" if all(item["status"] == "PASS" for item in summaries) and annual_summary["status"] == "PASS" else "FAIL",
    }
    output_path = result_dir / "python_acceptance_summary.json"
    output_path.write_text(json.dumps(overall, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"annual_8760: {annual_summary['status']}")
    print(f"overall: {overall['overall_status']}")
    return 0 if overall["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
