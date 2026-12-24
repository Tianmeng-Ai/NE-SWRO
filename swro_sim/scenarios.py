"""Deterministic benchmark and annual input-data generation.

The generated files are parameterized software-validation scenarios. They are
explicitly not labeled as measured meteorological data.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import PROJECT_ROOT, canonical_config_hash, load_config


SCENARIOS = {
    "summer_clear": {"seed": 101, "peak_irr": 980.0, "temp": 31.0, "wind": 6.0, "cloud": 0.06, "gust": 0.8, "tds": 36000.0},
    "summer_cloudy": {"seed": 202, "peak_irr": 850.0, "temp": 29.0, "wind": 7.0, "cloud": 0.45, "gust": 1.3, "tds": 37000.0},
    "winter_gusty": {"seed": 303, "peak_irr": 560.0, "temp": 7.0, "wind": 9.0, "cloud": 0.12, "gust": 2.0, "tds": 34000.0},
    "transition_variable": {"seed": 404, "peak_irr": 760.0, "temp": 20.0, "wind": 6.5, "cloud": 0.25, "gust": 1.6, "tds": 35000.0},
    "extreme_cutout": {"seed": 505, "peak_irr": 420.0, "temp": 25.0, "wind": 24.0, "cloud": 0.50, "gust": 3.2, "tds": 38000.0},
}


def _ar_noise(rng: np.random.Generator, n: int, sigma: float, phi: float = 0.82) -> np.ndarray:
    values = np.zeros(n)
    for idx in range(1, n):
        values[idx] = phi * values[idx - 1] + rng.normal(0.0, sigma)
    return values


def _cloud_factor(rng: np.random.Generator, n: int, cloud_probability: float) -> np.ndarray:
    factor = np.ones(n)
    event = 1.0
    for idx in range(n):
        if rng.random() < cloud_probability * 0.07:
            event = rng.uniform(0.18, 0.65)
        elif event < 0.999:
            event = min(1.0, event + rng.uniform(0.04, 0.12))
        factor[idx] = event
    return factor


def generate_scenario(name: str, config: dict | None = None) -> pd.DataFrame:
    cfg = config or load_config()
    spec = SCENARIOS[name]
    dt_s = int(cfg["scenario_sample_time_s"])
    n = int(24 * 3600 / dt_s)
    time_s = np.arange(n, dtype=float) * dt_s
    time_h = time_s / 3600.0
    rng = np.random.default_rng(spec["seed"])

    sunrise, sunset = (5.3, 19.7) if "summer" in name else (7.0, 17.0) if "winter" in name else (6.0, 18.0)
    phase = np.pi * (time_h - sunrise) / (sunset - sunrise)
    daylight = (time_h >= sunrise) & (time_h <= sunset)
    irradiance = np.zeros(n)
    irradiance[daylight] = spec["peak_irr"] * np.sin(phase[daylight]) ** 1.35
    irradiance *= _cloud_factor(rng, n, spec["cloud"])
    irradiance = np.clip(irradiance, 0.0, 1100.0)

    ambient_temp = spec["temp"] - 5.0 + 5.0 * np.cos(2 * np.pi * (time_h - 15.0) / 24.0)
    ambient_temp += _ar_noise(rng, n, 0.12, 0.9)

    wind_speed = spec["wind"] + 1.2 * np.sin(2 * np.pi * (time_h - 5.0) / 24.0)
    wind_speed += _ar_noise(rng, n, spec["gust"], 0.72)
    if name == "extreme_cutout":
        wind_speed += 2.2 * np.sin(2 * np.pi * time_h / 1.5)
    wind_speed = np.clip(wind_speed, 0.5, 30.0)

    feed_temp = ambient_temp - 1.5
    feed_tds = spec["tds"] + 600.0 * np.sin(2 * np.pi * time_h / 24.0)
    water_demand = 90.0 + 4.0 * np.sin(2 * np.pi * (time_h - 8.0) / 24.0)

    return pd.DataFrame({
        "time_s": time_s,
        "irradiance_w_m2": irradiance,
        "ambient_temp_c": ambient_temp,
        "wind_speed_m_s": wind_speed,
        "feed_temp_c": feed_temp,
        "feed_tds_mg_l": feed_tds,
        "water_demand_m3_h": water_demand,
    })


def generate_annual(config: dict | None = None, seed: int = 606) -> pd.DataFrame:
    cfg = config or load_config()
    n = 8760
    time_h = np.arange(n, dtype=float)
    day = (time_h // 24).astype(int)
    hour = time_h % 24
    rng = np.random.default_rng(seed)

    daylight_hours = 12.0 + 3.0 * np.sin(2 * np.pi * (day - 80) / 365.0)
    sunrise = 12.0 - daylight_hours / 2.0
    sunset = 12.0 + daylight_hours / 2.0
    phase = np.pi * (hour - sunrise) / np.maximum(daylight_hours, 1.0)
    irradiance = np.where((hour >= sunrise) & (hour <= sunset), 930.0 * np.maximum(np.sin(phase), 0.0) ** 1.35, 0.0)
    seasonal_solar = 0.72 + 0.28 * np.sin(2 * np.pi * (day - 80) / 365.0)
    cloud = np.clip(0.78 + _ar_noise(rng, n, 0.08, 0.9), 0.20, 1.0)
    irradiance = np.clip(irradiance * seasonal_solar * cloud, 0.0, 1100.0)

    ambient_temp = 15.0 + 14.0 * np.sin(2 * np.pi * (day - 110) / 365.0)
    ambient_temp += 4.0 * np.cos(2 * np.pi * (hour - 15.0) / 24.0) + _ar_noise(rng, n, 0.5, 0.8)
    wind_speed = 7.2 + 1.8 * np.cos(2 * np.pi * (day - 20) / 365.0)
    wind_speed += 1.0 * np.sin(2 * np.pi * (hour - 5.0) / 24.0) + _ar_noise(rng, n, 0.65, 0.76)
    wind_speed = np.clip(wind_speed, 0.5, 28.0)

    feed_tds = 35500.0 + 1500.0 * np.sin(2 * np.pi * (day - 30) / 365.0)
    water_demand = 90.0 + 3.0 * np.sin(2 * np.pi * (hour - 8.0) / 24.0)
    return pd.DataFrame({
        "time_s": time_h * 3600.0,
        "irradiance_w_m2": irradiance,
        "ambient_temp_c": ambient_temp,
        "wind_speed_m_s": wind_speed,
        "feed_temp_c": ambient_temp - 1.5,
        "feed_tds_mg_l": feed_tds,
        "water_demand_m3_h": water_demand,
    })


def write_all(output_dir: str | Path | None = None) -> dict:
    cfg = load_config()
    target = Path(output_dir) if output_dir else PROJECT_ROOT / "data" / "simulation"
    target.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "schema_version": "1.0",
        "data_class": "parameterized software-validation benchmark",
        "config_sha256": canonical_config_hash(cfg),
        "files": {},
    }
    for name in SCENARIOS:
        path = target / f"{name}.csv"
        generate_scenario(name, cfg).to_csv(path, index=False, float_format="%.10f", lineterminator="\n")
        manifest["files"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    annual_path = target / "annual_8760.csv"
    generate_annual(cfg).to_csv(annual_path, index=False, float_format="%.10f", lineterminator="\n")
    manifest["files"][annual_path.name] = hashlib.sha256(annual_path.read_bytes()).hexdigest()
    manifest_path = target / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(write_all(), ensure_ascii=False, indent=2))
