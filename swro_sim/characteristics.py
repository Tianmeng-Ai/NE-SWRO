"""Renewable and load characteristic statistics plus external-data adapter (A1).

Real coastal station data are not available yet (pending Q4). This module provides a
validated import path so measured/reanalysis CSV files can replace the parameterized
benchmark without touching the dispatch model.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import load_config
from .model import pv_power, wind_power


REQUIRED_COLUMNS = [
    "time_s",
    "irradiance_w_m2",
    "ambient_temp_c",
    "wind_speed_m_s",
    "feed_temp_c",
    "feed_tds_mg_l",
    "water_demand_m3_h",
]


def validate_input_frame(frame: pd.DataFrame) -> dict:
    missing = [col for col in REQUIRED_COLUMNS if col not in frame.columns]
    errors: list[str] = []
    warnings: list[str] = []
    if missing:
        errors.append(f"missing_columns: {missing}")
    else:
        if len(frame) < 2:
            errors.append("too_few_rows")
        numeric = frame[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce")
        if numeric.isna().any().any():
            errors.append("non_numeric_or_missing_values")
        time_s = numeric["time_s"].to_numpy()
        diffs = np.diff(time_s)
        if np.any(diffs <= 0):
            errors.append("time_not_strictly_increasing")
        elif np.max(np.abs(diffs - np.median(diffs))) > 1e-6 * max(np.median(diffs), 1.0):
            warnings.append("non_uniform_time_step")
        if (numeric["irradiance_w_m2"] < 0).any() or (numeric["wind_speed_m_s"] < 0).any():
            errors.append("negative_irradiance_or_wind")
        if (numeric["water_demand_m3_h"] <= 0).any():
            warnings.append("non_positive_water_demand")
    return {"valid": not errors, "errors": errors, "warnings": warnings, "rows": int(len(frame))}


def summarize_dataset(name: str, inputs: pd.DataFrame, cfg: dict) -> dict:
    validation = validate_input_frame(inputs)
    dt_h = float(np.median(np.diff(inputs["time_s"].to_numpy()))) / 3600.0
    p_re = np.array([
        pv_power(row.irradiance_w_m2, row.ambient_temp_c, row.wind_speed_m_s, cfg)
        + wind_power(row.wind_speed_m_s, cfg, row.ambient_temp_c)
        for row in inputs.itertuples(index=False)
    ])
    capacity = cfg["pv"]["capacity_kw"] + cfg["wind"]["capacity_kw"]
    ramps = np.diff(p_re) / max(dt_h, 1e-9)
    ro_min = cfg["ro"]["min_power_kw"]
    hourly = inputs["time_s"].to_numpy() / 3600.0
    if dt_h <= 1.01:
        hour_idx = np.floor(hourly % 24.0).astype(int) % 24
    else:
        hour_idx = np.arange(len(p_re)) % 24
    diurnal = [float(np.mean(p_re[hour_idx == h])) if np.any(hour_idx == h) else 0.0 for h in range(24)]
    summary = {
        "dataset": name,
        "rows": int(len(inputs)),
        "sample_time_h": dt_h,
        "validation": validation,
        "irradiance_w_m2": {
            "mean": float(inputs["irradiance_w_m2"].mean()),
            "max": float(inputs["irradiance_w_m2"].max()),
        },
        "wind_speed_m_s": {
            "mean": float(inputs["wind_speed_m_s"].mean()),
            "max": float(inputs["wind_speed_m_s"].max()),
            "min": float(inputs["wind_speed_m_s"].min()),
        },
        "ambient_temp_c": {
            "mean": float(inputs["ambient_temp_c"].mean()),
            "min": float(inputs["ambient_temp_c"].min()),
            "max": float(inputs["ambient_temp_c"].max()),
        },
        "renewable_available_kw": {
            "mean": float(np.mean(p_re)),
            "std": float(np.std(p_re)),
            "cv": float(np.std(p_re) / max(np.mean(p_re), 1e-12)),
            "max": float(np.max(p_re)),
            "capacity_factor": float(np.mean(p_re) / capacity),
            "ramp_rms_kw_per_h": float(np.sqrt(np.mean(ramps ** 2))),
            "ramp_abs_p95_kw_per_h": float(np.percentile(np.abs(ramps), 95)),
            "ramp_abs_max_kw_per_h": float(np.max(np.abs(ramps))),
        },
        "hours_below_ro_min_power": float(np.sum(p_re < ro_min) * dt_h),
        "hours_zero_renewable": float(np.sum(p_re <= 1e-6) * dt_h),
        "water_demand_m3_h": {
            "mean": float(inputs["water_demand_m3_h"].mean()),
            "min": float(inputs["water_demand_m3_h"].min()),
            "max": float(inputs["water_demand_m3_h"].max()),
        },
        "diurnal_renewable_mean_kw": diurnal,
    }
    if len(inputs) >= 8000 and abs(dt_h - 1.0) < 1e-6:
        index = pd.date_range("2025-01-01", periods=len(inputs), freq="h")
        summary["monthly_renewable_mean_kw"] = [
            float(np.mean(p_re[index.month == month])) for month in range(1, 13)
        ]
    return summary


def characterize_file(path: str | Path, cfg: dict | None = None) -> dict:
    config = cfg or load_config()
    frame = pd.read_csv(path)
    summary = summarize_dataset(Path(path).name, frame, config)
    summary["source_path"] = str(path)
    summary["data_status"] = "external_data_adapter_available_pending_Q4"
    return summary
