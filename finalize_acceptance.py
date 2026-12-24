#!/usr/bin/env python3
"""Create a consolidated evidence manifest after all acceptance runs."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from acceptance.config import PROJECT_ROOT, canonical_config_hash, load_config


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    cfg = load_config()
    py_summary_path = PROJECT_ROOT / "results" / "acceptance" / "python" / "python_acceptance_summary.json"
    cross_path = PROJECT_ROOT / "results" / "acceptance" / "cross_platform_summary.json"
    model_path = PROJECT_ROOT / "simulink_model" / "NE_SWRO_Acceptance.slx"
    py_summary = json.loads(py_summary_path.read_text(encoding="utf-8"))
    cross = json.loads(cross_path.read_text(encoding="utf-8"))
    matlab_path = PROJECT_ROOT / "results" / "acceptance" / "matlab" / "matlab_verification_summary.json"
    matlab = json.loads(matlab_path.read_text(encoding="utf-8")) if matlab_path.exists() else {}
    mix_comparison_path = PROJECT_ROOT / "results" / "acceptance" / "capacity_mix" / "capacity_mix_simulink_comparison.json"
    mix_comparison = json.loads(mix_comparison_path.read_text(encoding="utf-8")) if mix_comparison_path.exists() else {}
    overall = (
        "PASS"
        if py_summary["overall_status"] == "PASS"
        and cross["overall_status"] == "PASS"
        and matlab.get("overall_status") == "PASS"
        else "FAIL"
    )

    evidence_files = [
        PROJECT_ROOT / "ACCEPTANCE_REQUIREMENTS.md",
        PROJECT_ROOT / "config" / "system_config.json",
        PROJECT_ROOT / "data" / "acceptance" / "manifest.json",
        py_summary_path,
        cross_path,
        model_path,
        PROJECT_ROOT / "simulink_model" / "controller_ro_acceptance.m",
        PROJECT_ROOT / "simulink_model" / "pv_acceptance.m",
        PROJECT_ROOT / "simulink_model" / "wind_acceptance.m",
        PROJECT_ROOT / "simulink_model" / "init_acceptance.m",
        PROJECT_ROOT / "simulink_model" / "render_acceptance_scripts.m",
        PROJECT_ROOT / "results" / "acceptance" / "renewable_load_characteristics.json",
        PROJECT_ROOT / "results" / "acceptance" / "forecast_evaluation.json",
        PROJECT_ROOT / "results" / "acceptance" / "robustness_summary.json",
        PROJECT_ROOT / "results" / "acceptance" / "economics_summary.json",
        PROJECT_ROOT / "results" / "acceptance" / "simulink" / "annual_8760_timeseries.csv",
        PROJECT_ROOT / "generate_extended_report_figures.py",
        PROJECT_ROOT / "generate_simulation_evidence_figures.py",
        PROJECT_ROOT / "results" / "acceptance" / "extended_report_analysis.json",
        PROJECT_ROOT / "results" / "acceptance" / "simulation_evidence_analysis.json",
        matlab_path,
        PROJECT_ROOT / "matlab_verification" / "run_matlab_verification.m",
        PROJECT_ROOT / "figures" / "matlab_verification" / "fig_matlab_verification_consistency.png",
        PROJECT_ROOT / "figures" / "matlab_verification" / "fig_matlab_annual_monthly.png",
        PROJECT_ROOT / "figures" / "matlab_verification" / "fig_matlab_dispatch_comparison.png",
        PROJECT_ROOT / "figures" / "matlab_verification" / "fig_matlab_cross_platform_error.png",
        PROJECT_ROOT / "report" / "验收技术报告.tex",
        PROJECT_ROOT / "report" / "验收技术报告.pdf",
        PROJECT_ROOT / "acceptance" / "capacity_mix.py",
        PROJECT_ROOT / "run_capacity_mix_analysis.py",
        PROJECT_ROOT / "compare_capacity_mix_simulink.py",
        PROJECT_ROOT / "generate_capacity_mix_figures.py",
        PROJECT_ROOT / "simulink_model" / "render_config_scripts.m",
        PROJECT_ROOT / "simulink_model" / "build_capacity_mix_model.m",
        PROJECT_ROOT / "simulink_model" / "run_capacity_mix_simulink.m",
        PROJECT_ROOT / "results" / "acceptance" / "capacity_mix" / "capacity_mix_summary.json",
        mix_comparison_path,
        PROJECT_ROOT / "results" / "acceptance" / "capacity_mix" / "simulink_run_meta.json",
        PROJECT_ROOT / "figures" / "capacity_mix" / "fig_capacity_mix_metrics.png",
        PROJECT_ROOT / "figures" / "capacity_mix" / "fig_capacity_mix_seasonal.png",
        PROJECT_ROOT / "figures" / "capacity_mix" / "fig_capacity_scale.png",
        PROJECT_ROOT / "figures" / "capacity_mix" / "fig_capacity_mix_cross_platform.png",
        PROJECT_ROOT / "generate_case_signal_figures.py",
        PROJECT_ROOT / "report" / "case_curve_appendix.tex",
        PROJECT_ROOT / "results" / "acceptance" / "case_curve_manifest.json",
    ]
    evidence_files += sorted((PROJECT_ROOT / "figures" / "case_curves").glob("*.png"))
    evidence_files += sorted((PROJECT_ROOT / "results" / "acceptance" / "robustness").glob("*_timeseries.csv"))
    manifest = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "algorithm_version": cfg["algorithm_version"],
        "config_sha256": canonical_config_hash(cfg),
        "overall_status": overall,
        "evidence_level": "CONDITIONAL",
        "reason_for_conditional_level": "All software acceptance checks pass; benchmark meteorology is parameterized rather than measured project data.",
        "python_status": py_summary["overall_status"],
        "cross_platform_status": cross["overall_status"],
        "matlab_verification_status": matlab.get("overall_status", "NOT_RUN"),
        "capacity_mix_simulink_status": mix_comparison.get("overall_status", "NOT_RUN"),
        "evidence_files": {str(path.relative_to(PROJECT_ROOT)): sha256(path) for path in evidence_files},
    }
    output = PROJECT_ROOT / "results" / "acceptance" / "acceptance_evidence_manifest.json"
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
