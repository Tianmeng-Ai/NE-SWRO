"""Quasi-steady electrical screening at the PCC (indicative, pending Q6 parameters).

Only steady-state voltage deviation, transformer loading, reactive-power adequacy and
grid-side power factor are screened. Electromagnetic transients, frequency dynamics,
harmonics, protection coordination and islanding controls are outside this module.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def screen_electrical(results: pd.DataFrame, cfg: dict) -> dict:
    gc = cfg["grid_connection"]
    ro = cfg["ro"]
    v_ll = gc["voltage_level_kv"] * 1000.0
    s_sc = gc["short_circuit_capacity_mva"] * 1e6
    z_ohm = v_ll ** 2 / s_sc
    xr = gc["x_r_ratio"]
    r_ohm = z_ohm / np.sqrt(1.0 + xr ** 2)
    x_ohm = r_ohm * xr

    p_grid = results["p_grid_kw"].to_numpy(dtype=float)
    p_ro = results["p_ro_kw"].to_numpy(dtype=float)
    p_pv = results["p_pv_kw"].to_numpy(dtype=float)
    p_wind = results["p_wind_kw"].to_numpy(dtype=float)

    tan_ro = np.tan(np.arccos(ro["station_power_factor"]))
    tan_inv = np.tan(np.arccos(cfg["pv"]["reactive_power_capability_pf"]))
    q_load = p_ro * tan_ro
    q_inv_cap = (cfg["pv"]["capacity_kw"] + cfg["wind"]["capacity_kw"]) * tan_inv
    q_support = np.minimum(q_load, q_inv_cap)
    q_grid = q_load - q_support
    s_grid = np.sqrt(p_grid ** 2 + q_grid ** 2)
    loading = s_grid / gc["transformer_rating_kva"]
    drop_pu = (p_grid * 1000.0 * r_ohm + q_grid * 1000.0 * x_ohm) / (v_ll ** 2)
    v_pu = 1.0 - drop_pu
    pf = np.where(s_grid > 1e-9, p_grid / np.maximum(s_grid, 1e-9), 1.0)

    v_min = float(np.min(v_pu))
    v_max = float(np.max(v_pu))
    loading_max = float(np.max(loading))
    pf_min = float(np.min(pf))
    within = (
        v_min >= gc["voltage_min_pu"] - 1e-9
        and v_max <= gc["voltage_max_pu"] + 1e-9
        and loading_max <= 1.0 + 1e-9
        and pf_min >= gc["power_factor_min"] - 1e-9
    )
    return {
        "provisional": True,
        "pending": "Q6",
        "note": "Quasi-steady screening only; frequency dynamics, harmonics, protection and transients are not evaluated.",
        "voltage_pcc_min_pu": v_min,
        "voltage_pcc_max_pu": v_max,
        "transformer_loading_max_pu": loading_max,
        "grid_power_factor_min": pf_min,
        "reactive_capability_margin_kvar": float(np.min(q_inv_cap - q_support)),
        "within_provisional_limits": bool(within),
    }
