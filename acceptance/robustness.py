"""Extreme-condition, N-1, forecast/parameter-disturbance and weight-sensitivity study (A8)."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from .metrics import evaluate_case
from .model import simulate_case
from .scenarios import generate_annual, generate_scenario


def deep_update(base: dict, updates: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_update(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _overcast(inputs: pd.DataFrame) -> pd.DataFrame:
    frame = inputs.copy()
    frame["irradiance_w_m2"] = frame["irradiance_w_m2"] * 0.15
    frame["wind_speed_m_s"] = np.clip(frame["wind_speed_m_s"] * 0.6, 0.5, 30.0)
    return frame


def _calm(inputs: pd.DataFrame) -> pd.DataFrame:
    frame = inputs.copy()
    frame["wind_speed_m_s"] = np.clip(2.0 + 0.15 * (frame["wind_speed_m_s"] - frame["wind_speed_m_s"].mean()), 0.5, 4.0)
    frame["irradiance_w_m2"] = frame["irradiance_w_m2"] * 0.9
    return frame


def _summarize(name: str, description: str, results: pd.DataFrame, cfg: dict) -> dict:
    summary = evaluate_case(results, cfg, name, apply_grid_share_check=False)
    m = summary["metrics"]
    constraint_checks = {k: v for k, v in summary["checks"].items() if k not in ("grid_energy_share", "water_shortage")}
    dt_h = float(np.median(np.diff(results["time_s"].to_numpy()))) / 3600.0
    shortage_steps = results["water_shortage_m3"].to_numpy() > 1e-9
    return {
        "case": name,
        "description": description,
        "status": "PASS" if all(constraint_checks.values()) else "FAIL",
        "failed_constraints": [k for k, v in constraint_checks.items() if not v],
        "water_shortage_check": bool(summary["checks"]["water_shortage"]),
        "grid_share_check": bool(summary["checks"]["grid_energy_share"]),
        "shortage_hours": float(shortage_steps.sum() * dt_h),
        "resilience": {
            "water_shortage_volume_m3": m["water_shortage_volume_m3"],
            "unserved_energy_kwh": m["unserved_energy_kwh"],
            "tank_min_m3": m["tank_min_m3"],
        },
        "metrics": {
            "cv_suppression": m["cv_suppression"],
            "ramp_suppression": m["ramp_suppression"],
            "grid_energy_share": m["grid_energy_share"],
            "renewable_utilization": m["renewable_utilization"],
            "curtailment_kwh": m["curtailment_kwh"],
            "battery_soh_end": m["battery_soh_end"],
            "water_production_m3": m["water_production_m3"],
            "max_power_balance_residual_kw": m["max_power_balance_residual_kw"],
        },
    }


def robustness_cases(cfg: dict) -> list[dict]:
    annual = generate_annual(cfg)
    specs = [
        {
            "name": "overcast_low_irradiance",
            "description": "连续低辐照/阴天：辐照降至基准15%，风速降至60%",
            "inputs": _overcast(generate_scenario("summer_cloudy", cfg)),
            "overrides": {},
        },
        {
            "name": "calm_low_wind",
            "description": "无风/小风：风速压至0.5~4 m/s，辐照90%",
            "inputs": _calm(generate_scenario("transition_variable", cfg)),
            "overrides": {},
        },
        {
            "name": "islanded_grid_outage",
            "description": "备用电网失联（离网）：仅新能源+储能+储罐，允许记录失供风险",
            "inputs": generate_scenario("summer_clear", cfg),
            "overrides": {"grid_backup": {"enabled": False}, "allow_shortage": True},
        },
        {
            "name": "islanded_low_re",
            "description": "离网叠加低辐照：允许供水缺口以量化失供风险",
            "inputs": _overcast(generate_scenario("summer_cloudy", cfg)),
            "overrides": {"grid_backup": {"enabled": False}, "allow_shortage": True},
        },
        {
            "name": "battery_aged_soh80",
            "description": "储能寿命末段（SOH=80%）年度运行",
            "inputs": annual,
            "overrides": {"battery": {"soh_initial": 0.80}},
        },
        {
            "name": "pv_string_outage_50pct",
            "description": "光伏N-1：可用容量降为50%",
            "inputs": generate_scenario("summer_clear", cfg),
            "overrides": {"pv": {"capacity_kw": 300.0}},
        },
        {
            "name": "wind_turbine_outage_33pct",
            "description": "风机N-1：可用容量降为2/3",
            "inputs": generate_scenario("winter_gusty", cfg),
            "overrides": {"wind": {"capacity_kw": 600.0}},
        },
        {
            "name": "bess_derated_50pct",
            "description": "储能N-1：容量/功率降为50%",
            "inputs": generate_scenario("transition_variable", cfg),
            "overrides": {"battery": {"capacity_kwh": 600.0, "max_power_kw": 200.0}},
        },
    ]
    return specs


def run_robustness(cfg: dict) -> dict:
    cases_out = []
    for spec in robustness_cases(cfg):
        case_cfg = deep_update(cfg, spec["overrides"])
        try:
            results = simulate_case(spec["inputs"], case_cfg)
            cases_out.append(_summarize(spec["name"], spec["description"], results, case_cfg))
        except RuntimeError as exc:
            cases_out.append({"case": spec["name"], "description": spec["description"], "status": "INFEASIBLE", "error": str(exc)})
    return {"schema_version": "1.0", "cases": cases_out}


def monte_carlo(cfg: dict, samples: int = 30) -> dict:
    rng = np.random.default_rng(20261223)
    base_inputs = generate_scenario("transition_variable", cfg)
    rows = []
    for idx in range(samples):
        frame = base_inputs.copy()
        frame["wind_speed_m_s"] = np.clip(frame["wind_speed_m_s"] * np.clip(rng.normal(1.0, 0.10), 0.4, 1.8), 0.5, 30.0)
        frame["irradiance_w_m2"] = np.maximum(frame["irradiance_w_m2"] * np.clip(rng.normal(1.0, 0.08), 0.4, 1.6), 0.0)
        frame["water_demand_m3_h"] = np.maximum(frame["water_demand_m3_h"] * np.clip(rng.normal(1.0, 0.05), 0.8, 1.2), 50.0)
        candidate = deep_update(cfg, {"allow_shortage": True})
        results = simulate_case(frame, candidate)
        summary = evaluate_case(results, candidate, "monte_carlo", apply_grid_share_check=False)
        m = summary["metrics"]
        hard = {k: v for k, v in summary["checks"].items() if k not in ("grid_energy_share", "water_shortage")}
        rows.append({
            "sample": idx + 1,
            "hard_constraints_pass": all(hard.values()),
            "water_shortage_m3": m["water_shortage_volume_m3"],
            "unserved_energy_kwh": m["unserved_energy_kwh"],
            "grid_energy_share": m["grid_energy_share"],
            "renewable_utilization": m["renewable_utilization"],
            "cv_suppression": m["cv_suppression"],
            "ramp_suppression": m["ramp_suppression"],
            "tank_min_m3": m["tank_min_m3"],
        })
    frame_out = pd.DataFrame(rows)
    return {
        "samples": samples,
        "disturbance": "wind speed N(1,0.10), irradiance N(1,0.08), water demand N(1,0.05), seed 20261223",
        "probability_hard_constraints_pass": float(frame_out["hard_constraints_pass"].mean()),
        "probability_no_water_shortage": float((frame_out["water_shortage_m3"] <= 1e-9).mean()),
        "mean_grid_energy_share": float(frame_out["grid_energy_share"].mean()),
        "p95_grid_energy_share": float(frame_out["grid_energy_share"].quantile(0.95)),
        "mean_renewable_utilization": float(frame_out["renewable_utilization"].mean()),
        "mean_cv_suppression": float(frame_out["cv_suppression"].mean()),
        "mean_ramp_suppression": float(frame_out["ramp_suppression"].mean()),
        "min_tank_m3": float(frame_out["tank_min_m3"].min()),
        "expected_unserved_energy_kwh": float(frame_out["unserved_energy_kwh"].mean()),
        "p95_unserved_energy_kwh": float(frame_out["unserved_energy_kwh"].quantile(0.95)),
    }


def weight_sensitivity(cfg: dict) -> list[dict]:
    annual_inputs = generate_annual(cfg)
    variants = {
        "baseline": {},
        "relaxed_smoothness_energy_focus": {"controller": {"weights": {
            "stability": 1.0, "membrane": 0.25, "sec": 0.4, "curtailment": 1.0,
        }}},
        "smoothness_priority": {"controller": {"weights": {"stability": 4.0, "membrane": 1.0}}},
    }
    rows = []
    for name, overrides in variants.items():
        candidate = deep_update(cfg, overrides)
        try:
            results = simulate_case(annual_inputs, candidate)
            summary = evaluate_case(results, candidate, "annual_8760")
        except RuntimeError as exc:
            rows.append({"variant": name, "weights": candidate["controller"]["weights"], "status": "INFEASIBLE", "error": str(exc)})
            continue
        m = summary["metrics"]
        rows.append({
            "variant": name,
            "weights": candidate["controller"]["weights"],
            "status": summary["status"],
            "grid_energy_share": m["grid_energy_share"],
            "renewable_utilization": m["renewable_utilization"],
            "curtailment_kwh": m["curtailment_kwh"],
            "cv_suppression": m["cv_suppression"],
            "ramp_suppression": m["ramp_suppression"],
            "mean_sec_kwh_m3": m["mean_sec_kwh_m3"],
            "tank_min_m3": m["tank_min_m3"],
        })
    return rows
