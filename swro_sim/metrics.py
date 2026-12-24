"""Simulation metrics and hard-constraint evaluation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .electrical import screen_electrical


def _cv(values: np.ndarray) -> float:
    mean = float(np.mean(values))
    return float(np.std(values) / max(abs(mean), 1e-12))


def _rms_diff(values: np.ndarray) -> float:
    if len(values) < 2:
        return 0.0
    return float(np.sqrt(np.mean(np.diff(values) ** 2)))


def evaluate_case(results: pd.DataFrame, cfg: dict, scenario_name: str, apply_grid_share_check: bool = True) -> dict:
    base = results["p_ro_baseline_kw"].to_numpy()
    opt = results["p_ro_kw"].to_numpy()
    cv_base = _cv(base)
    cv_opt = _cv(opt)
    ramp_base = _rms_diff(base)
    ramp_opt = _rms_diff(opt)
    eta_cv = (cv_base - cv_opt) / max(cv_base, 1e-12)
    eta_ramp = (ramp_base - ramp_opt) / max(ramp_base, 1e-12)
    dt_h = float(np.median(np.diff(results["time_s"].to_numpy()))) / 3600.0
    total_re_available = float(results["p_re_available_kw"].sum() * dt_h)
    total_re_usable = float(results["p_re_kw"].sum() * dt_h)
    total_grid = float(results["p_grid_kw"].sum() * dt_h)
    total_bus_curtail = float(results["p_curtail_kw"].sum() * dt_h)
    total_export_curtail = float(results["p_export_curtail_kw"].sum() * dt_h)
    total_curtail = total_bus_curtail + total_export_curtail
    total_water = float(results["permeate_m3_h"].sum() * dt_h)
    total_ro_energy = float(results["p_ro_kw"].sum() * dt_h)
    total_bess_loss = float(results["p_bess_loss_kw"].sum() * dt_h)
    total_bess_aux = float(results["p_bess_aux_kw"].sum() * dt_h)
    total_bess_throughput = float(results["p_bess_kw"].abs().sum() * dt_h)
    total_unserved = float(results["unmet_power_kw"].sum() * dt_h) if "unmet_power_kw" in results.columns else 0.0
    grid_share = total_grid / max(total_ro_energy, 1e-12)
    grid_limit_applies = apply_grid_share_check and scenario_name not in cfg["simulation"].get("grid_share_exempt_scenarios", [])
    export_limit = cfg["grid_connection"]["pcc_export_limit_kw"]
    export_tol = cfg["simulation"]["export_limit_tolerance_kw"]

    checks = {
        "cv_suppression": eta_cv >= cfg["simulation"]["minimum_cv_suppression"],
        "ramp_suppression": eta_ramp >= cfg["simulation"]["minimum_ramp_suppression"],
        "power_balance": float(results["power_balance_residual_kw"].abs().max()) <= cfg["simulation"]["power_balance_tolerance_kw"],
        "soc_lower": float(results["soc_next"].min()) >= cfg["battery"]["soc_min"] - 1e-9,
        "soc_upper": float(results["soc_next"].max()) <= cfg["battery"]["soc_max"] + 1e-9,
        "battery_power": float(results["p_bess_kw"].abs().max()) <= cfg["battery"]["max_power_kw"] + 1e-9,
        "battery_soh_floor": float(results["soh_next"].min()) >= cfg["simulation"]["minimum_soh"] - 1e-9,
        "renewable_export_limit": float(results["p_re_kw"].max()) <= export_limit + export_tol,
        "reverse_power_flow": (cfg["grid_connection"].get("allow_reverse_flow", False)) or float(results["p_grid_kw"].min()) >= -1e-9,
        "ro_operating_range": bool(((opt == 0.0) | ((opt >= cfg["ro"]["min_power_kw"] - 1e-9) & (opt <= cfg["ro"]["max_power_kw"] + 1e-9))).all()),
        "ro_ramp": float(np.max(np.abs(np.diff(opt)))) <= cfg["ro"]["ramp_limit_kw_per_h"] * dt_h + 1e-9,
        "water_quality": float(results["permeate_tds_mg_l"].max()) <= cfg["ro"]["permeate_tds_limit_mg_l"] + 1e-9,
        "tank_reserve": float(results["tank_next_m3"].min()) >= cfg["water_tank"]["reserve_min_m3"] - 1e-9,
        "water_shortage": float(results["water_shortage_m3"].max()) <= 1e-9,
        "grid_energy_share": (not grid_limit_applies) or grid_share <= cfg["simulation"]["normal_scenario_grid_energy_share_max"] + 1e-9,
    }
    status = "PASS" if all(checks.values()) else "FAIL"

    ro = cfg["ro"]
    ro_breakdown = {
        "pump_kwh": total_ro_energy * ro["pump_power_fraction"],
        "booster_kwh": total_ro_energy * ro["booster_power_fraction"],
        "pretreatment_kwh": total_ro_energy * ro["pretreatment_power_fraction"],
        "auxiliary_kwh": total_ro_energy * ro["auxiliary_power_fraction"],
    }
    screening = screen_electrical(results, cfg)

    return {
        "scenario": scenario_name,
        "status": status,
        "checks": checks,
        "metrics": {
            "cv_baseline": cv_base,
            "cv_optimized": cv_opt,
            "cv_suppression": eta_cv,
            "ramp_rms_baseline_kw": ramp_base,
            "ramp_rms_optimized_kw": ramp_opt,
            "ramp_suppression": eta_ramp,
            "renewable_available_energy_kwh": total_re_available,
            "renewable_usable_energy_kwh": total_re_usable,
            "renewable_energy_kwh": total_re_available,
            "ro_energy_kwh": total_ro_energy,
            "grid_energy_kwh": total_grid,
            "grid_energy_share": grid_share,
            "bus_curtailment_kwh": total_bus_curtail,
            "export_limit_curtailment_kwh": total_export_curtail,
            "curtailment_kwh": total_curtail,
            "curtailment_ratio": total_curtail / max(total_re_available, 1e-12),
            "renewable_utilization": 1.0 - total_curtail / max(total_re_available, 1e-12),
            "water_production_m3": total_water,
            "mean_sec_kwh_m3": total_ro_energy / max(total_water, 1e-12),
            "battery_loss_kwh": total_bess_loss,
            "battery_auxiliary_kwh": total_bess_aux,
            "battery_throughput_kwh": total_bess_throughput,
            "battery_equivalent_cycles": total_bess_throughput / (2.0 * cfg["battery"]["capacity_kwh"]),
            "battery_soh_end": float(results["soh_next"].iloc[-1]),
            "unserved_energy_kwh": total_unserved,
            "water_shortage_volume_m3": float(results["water_shortage_m3"].sum() * dt_h),
            "ro_energy_breakdown_kwh": ro_breakdown,
            "ro_station_power_factor": ro["station_power_factor"],
            "ro_current_thd": ro["current_thd"],
            "max_power_balance_residual_kw": float(results["power_balance_residual_kw"].abs().max()),
            "soc_min": float(results["soc_next"].min()),
            "soc_max": float(results["soc_next"].max()),
            "tank_min_m3": float(results["tank_next_m3"].min()),
            "permeate_tds_max_mg_l": float(results["permeate_tds_mg_l"].max()),
            "renewable_headroom_over_export_limit_kw": float(results["p_re_available_kw"].max() - export_limit),
            "electrical_screening": screening,
        },
    }
