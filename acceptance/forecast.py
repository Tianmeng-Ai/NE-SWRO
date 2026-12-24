"""Explicit renewable-power forecast evaluation and forecast-error sensitivity (A7)."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from .config import load_config
from .metrics import evaluate_case
from .model import pv_power, simulate_case, wind_power


def renewable_available_series(inputs: pd.DataFrame, cfg: dict) -> np.ndarray:
    values = []
    for record in inputs.itertuples(index=False):
        p_pv = pv_power(record.irradiance_w_m2, record.ambient_temp_c, record.wind_speed_m_s, cfg)
        p_wind = wind_power(record.wind_speed_m_s, cfg, record.ambient_temp_c)
        values.append(p_pv + p_wind)
    return np.asarray(values, dtype=float)


def ewma_level(series: np.ndarray, alpha: float) -> np.ndarray:
    level = np.zeros_like(series, dtype=float)
    level[0] = series[0]
    for idx in range(1, len(series)):
        level[idx] = alpha * series[idx] + (1.0 - alpha) * level[idx - 1]
    return level


def forecast_metrics(series: np.ndarray, alpha: float, horizon: int, capacity_kw: float) -> dict:
    level = ewma_level(series, alpha)
    if horizon >= len(series):
        return {"mae_kw": float("nan"), "rmse_kw": float("nan"), "nrmse": float("nan"), "bias_kw": float("nan")}
    pred = level[:-horizon]
    actual = series[horizon:]
    err = pred - actual
    rmse = float(np.sqrt(np.mean(err ** 2)))
    return {
        "mae_kw": float(np.mean(np.abs(err))),
        "rmse_kw": rmse,
        "nrmse": float(rmse / max(capacity_kw, 1e-9)),
        "bias_kw": float(np.mean(pred - actual)),
    }


def evaluate_forecast(inputs: pd.DataFrame, cfg: dict, alpha_values: tuple[float, ...] = (0.2, 0.35, 0.5, 0.65, 0.8)) -> dict:
    series = renewable_available_series(inputs, cfg)
    alpha = float(cfg["controller"]["forecast_alpha"])
    capacity = cfg["pv"]["capacity_kw"] + cfg["wind"]["capacity_kw"]
    dt_h = float(np.median(np.diff(inputs["time_s"].to_numpy()))) / 3600.0
    horizons = [1, 3, 6]
    result = {
        "method": "ewma_one_step_level_forecast",
        "alpha": alpha,
        "definitions": {
            "forecast": "level[t] = alpha * P_available[t] + (1-alpha) * level[t-1]; prediction for t+h equals level[t]",
            "nrmse": "RMSE divided by total installed renewable capacity",
        },
        "horizon_metrics": {
            f"{h}_step": {
                "horizon_hours": h * dt_h,
                "metrics": forecast_metrics(series, alpha, h, capacity),
            }
            for h in horizons
        },
        "alpha_sensitivity_one_step": [
            {"alpha": a, **forecast_metrics(series, a, 1, capacity)} for a in alpha_values
        ],
        "persistence_reference_one_step": forecast_metrics(series, 1.0, 1, capacity),
    }
    return result


def forecast_error_sensitivity(cfg: dict, datasets: dict[str, pd.DataFrame]) -> list[dict]:
    rows = []
    for name, inputs in datasets.items():
        for nrmse in (0.0, 0.05, 0.10, 0.20):
            candidate = copy.deepcopy(cfg)
            candidate["controller"]["forecast_error_nrmse"] = nrmse
            candidate["controller"]["forecast_error_seed"] = 9001
            try:
                results = simulate_case(inputs, candidate)
                summary = evaluate_case(results, candidate, name)
                metrics = summary["metrics"]
                rows.append({
                    "scenario": name,
                    "forecast_nrmse": nrmse,
                    "status": summary["status"],
                    "cv_suppression": metrics["cv_suppression"],
                    "ramp_suppression": metrics["ramp_suppression"],
                    "grid_energy_share": metrics["grid_energy_share"],
                    "renewable_utilization": metrics["renewable_utilization"],
                    "tank_min_m3": metrics["tank_min_m3"],
                    "soc_min": metrics["soc_min"],
                    "failed_checks": [k for k, v in summary["checks"].items() if not v],
                })
            except RuntimeError as exc:
                rows.append({"scenario": name, "forecast_nrmse": nrmse, "status": "INFEASIBLE", "error": str(exc)})
    return rows
