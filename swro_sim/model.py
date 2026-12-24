"""Closed-loop renewable, storage, SWRO and water-tank reference model.

Baseline: simulation-3.0.0 (see SIMULATION_REQUIREMENTS.md and MODEL_UPGRADE_NOTES.md).
Scope is the quasi-steady dispatch layer; converter switching dynamics, protection and
electromagnetic transients remain out of scope (pending Q6).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def pv_power(irradiance: float, ambient_temp: float, wind_speed: float, cfg: dict) -> float:
    """PV AC power with temperature derate, discrete inverter efficiency curve and clipping."""
    p = cfg["pv"]
    cell_temp = ambient_temp + (p["noct_c"] - 20.0) / 800.0 * irradiance * max(1.0 - 0.1 * wind_speed, 0.5)
    temp_factor = max(0.0, 1.0 + p["temp_coeff_per_c"] * (cell_temp - p["t_stc_c"]))
    p_dc = (
        p["capacity_kw"] * irradiance / p["g_stc_w_m2"] * temp_factor
        * p["dc_system_efficiency"] * p["availability"]
    )
    load_ratio = min(max(p_dc / max(p["inverter_rated_kw"], 1e-9), 0.0), 1.0)
    eta_inv = p["inverter_efficiency_rated"] - p["inverter_light_load_loss_coeff"] * (1.0 - load_ratio) ** 2
    eta_inv = max(p["inverter_min_efficiency"], eta_inv)
    p_ac = p_dc * eta_inv * p["mppt_efficiency"]
    return max(0.0, min(p_ac, p["inverter_rated_kw"]))


def wind_power(reference_wind_speed: float, cfg: dict, ambient_temp_c: float = 15.0) -> float:
    """Wind AC power with hub-height shear and air-density correction, clipped at rated."""
    p = cfg["wind"]
    hub_speed = reference_wind_speed * (p["hub_height_m"] / p["reference_height_m"]) ** p["shear_exponent"]
    if hub_speed < p["cut_in_m_s"] or hub_speed > p["cut_out_m_s"]:
        return 0.0
    if hub_speed >= p["rated_m_s"]:
        raw = p["capacity_kw"]
    else:
        numerator = hub_speed ** 3 - p["cut_in_m_s"] ** 3
        denominator = p["rated_m_s"] ** 3 - p["cut_in_m_s"] ** 3
        raw = p["capacity_kw"] * numerator / denominator
    air_density = p["air_pressure_pa"] / (p["gas_constant_dry_air"] * (ambient_temp_c + 273.15))
    density_factor = air_density / p["standard_air_density_kg_m3"]
    p_ac = raw * density_factor * p["availability"]
    return max(0.0, min(p_ac, p["capacity_kw"]))


def renewable_output(p_pv: float, p_wind: float, cfg: dict) -> tuple[float, float, float]:
    """Split available renewable power into grid-connection-limited usable power and export curtailment."""
    available = p_pv + p_wind
    limit = cfg["grid_connection"]["pcc_export_limit_kw"]
    if cfg["grid_connection"].get("restrict_export", True):
        usable = min(available, limit)
    else:
        usable = available
    return float(available), float(usable), float(available - usable)


def battery_soh(throughput_kwh: float, cfg: dict) -> float:
    bat = cfg["battery"]
    efc = throughput_kwh / (2.0 * bat["capacity_kwh"])
    return max(bat["degradation_floor_soh"], 1.0 - bat["degradation_per_efc"] * efc)


def initial_battery_throughput(cfg: dict) -> float:
    bat = cfg["battery"]
    soh_initial = float(bat.get("soh_initial", 1.0))
    if bat["degradation_per_efc"] <= 0.0 or soh_initial >= 1.0:
        return 0.0
    efc = (1.0 - soh_initial) / bat["degradation_per_efc"]
    return max(0.0, efc * 2.0 * bat["capacity_kwh"])


def ro_operating_point(power_kw: float, feed_temp_c: float, feed_tds_mg_l: float, cfg: dict) -> dict[str, float]:
    ro = cfg["ro"]
    if power_kw <= 0.0:
        return {"permeate_m3_h": 0.0, "sec_kwh_m3": 0.0, "permeate_tds_mg_l": 0.0, "pressure_bar": 0.0, "recovery": 0.0}
    load = power_kw / ro["design_power_kw"]
    # The controller can compensate cold-water viscosity with pressure/flow
    # adjustment inside the declared 420 kW operating envelope. The bounded
    # factor avoids silently demanding more water than the installed train can
    # produce while retaining a conservative cold-water derate.
    temp_factor = np.clip(np.exp(0.018 * (feed_temp_c - 25.0)), 0.90, 1.18)
    permeate = ro["design_permeate_m3_h"] * load * (0.85 + 0.15 * load) * temp_factor
    permeate = max(permeate, 1e-9)
    osmotic_bar = 0.0007 * feed_tds_mg_l * (feed_temp_c + 273.15) / 298.15
    pressure = osmotic_bar * 1.15 + (ro["design_pressure_bar"] - osmotic_bar * 1.15) * max(load, 0.01) ** 0.40
    recovery = float(np.clip(ro["design_recovery"] * np.sqrt(max(load, 0.0)), 0.20, 0.50))
    rejection = 0.9975 - 0.00045 * max(0.0, 1.0 - load) - 0.000015 * max(feed_temp_c - 25.0, 0.0)
    rejection = float(np.clip(rejection, 0.995, 0.999))
    permeate_tds = feed_tds_mg_l * (1.0 - rejection)
    return {
        "permeate_m3_h": float(permeate),
        "sec_kwh_m3": float(power_kw / permeate),
        "permeate_tds_mg_l": float(permeate_tds),
        "pressure_bar": float(pressure),
        "recovery": recovery,
    }


@dataclass
class ControllerState:
    soc: float
    tank_m3: float
    previous_ro_kw: float
    forecast_kw: float
    throughput_kwh: float = 0.0


def _allocate_bus(p_re: float, p_ro: float, soc: float, throughput_kwh: float, dt_h: float, cfg: dict) -> dict[str, float]:
    bat = cfg["battery"]
    grid_cfg = cfg["grid_backup"]
    soc_min = bat["soc_min"]
    soc_max = bat["soc_max"]
    eta_c = bat["charge_efficiency"]
    eta_d = bat["discharge_efficiency"]
    p_max = bat["max_power_kw"]
    soh_now = battery_soh(throughput_kwh, cfg)
    capacity_now = bat["capacity_kwh"] * soh_now
    p_aux = bat["pcs_auxiliary_kw"]

    if p_re >= p_ro + p_aux:
        surplus = p_re - p_ro - p_aux
        charge_headroom = max(0.0, (soc_max - soc) * capacity_now / (eta_c * dt_h))
        p_charge = min(surplus, p_max, charge_headroom)
        p_bess = p_charge
        p_curtail = surplus - p_charge
        p_grid = 0.0
    else:
        deficit = p_ro + p_aux - p_re
        discharge_available = max(0.0, (soc - soc_min) * capacity_now * eta_d / dt_h)
        p_discharge = min(deficit, p_max, discharge_available)
        p_bess = -p_discharge
        remaining = deficit - p_discharge
        p_grid = min(remaining, grid_cfg["max_power_kw"]) if grid_cfg["enabled"] else 0.0
        p_curtail = 0.0

    unmet_power = max(0.0, p_ro + p_aux + p_bess - p_re - p_grid)

    if p_bess >= 0.0:
        soc_raw = soc + p_bess * eta_c * dt_h / capacity_now
    else:
        soc_raw = soc + p_bess / eta_d * dt_h / capacity_now
    soc_hi = min(soc_raw, soc_max)
    soc_next = max(soc_hi - bat["self_discharge_rate_per_h"] * dt_h, soc_min)
    self_discharge_loss_kw = max(0.0, soc_hi - soc_next) * capacity_now / dt_h

    if p_bess >= 0.0:
        conversion_loss_kw = p_bess * (1.0 - eta_c)
    else:
        conversion_loss_kw = (-p_bess) * (1.0 / eta_d - 1.0)
    p_bess_loss_kw = conversion_loss_kw + self_discharge_loss_kw

    throughput_next = throughput_kwh + abs(p_bess) * dt_h
    soh_next = battery_soh(throughput_next, cfg)
    residual = p_re + p_grid + unmet_power - p_ro - p_aux - p_bess - p_curtail
    return {
        "p_bess_kw": float(p_bess),
        "p_curtail_kw": float(p_curtail),
        "p_grid_kw": float(p_grid),
        "soc_next": float(soc_next),
        "unmet_power_kw": float(unmet_power),
        "power_balance_residual_kw": float(residual),
        "p_bess_loss_kw": float(p_bess_loss_kw),
        "p_bess_aux_kw": float(p_aux),
        "soh_next": float(soh_next),
        "throughput_next_kwh": float(throughput_next),
    }


def _baseline_power(p_re: float, cfg: dict) -> float:
    ro = cfg["ro"]
    if p_re < ro["min_power_kw"]:
        return 0.0
    return float(min(p_re, ro["max_power_kw"]))


def dispatch_step(
    p_re: float,
    feed_temp_c: float,
    feed_tds_mg_l: float,
    water_demand_m3_h: float,
    state: ControllerState,
    dt_h: float,
    cfg: dict,
    forecast_error_kw: float = 0.0,
) -> tuple[dict[str, float], ControllerState]:
    ro = cfg["ro"]
    tank_cfg = cfg["water_tank"]
    ctrl = cfg["controller"]
    weights = ctrl["weights"]
    bat = cfg["battery"]
    allow_shortage = bool(cfg.get("allow_shortage", False))
    forecast = ctrl["forecast_alpha"] * p_re + (1.0 - ctrl["forecast_alpha"]) * state.forecast_kw
    forecast_used = max(0.0, forecast + forecast_error_kw)
    soc_target = float(np.clip(
        bat["soc_nominal_target"] + 0.16 * (ro["design_power_kw"] - forecast_used) / ro["design_power_kw"],
        0.36, 0.76,
    ))

    candidates = [0.0]
    candidates.extend(np.arange(ro["min_power_kw"], ro["max_power_kw"] + ro["candidate_step_kw"] * 0.5, ro["candidate_step_kw"]).tolist())
    ramp_limit = ro["ramp_limit_kw_per_h"] * dt_h + 1e-12
    best: dict[str, float] | None = None
    best_objective = float("inf")

    for candidate in candidates:
        if state.previous_ro_kw > 0.0 and candidate > 0.0 and abs(candidate - state.previous_ro_kw) > ramp_limit:
            continue
        if state.previous_ro_kw <= 0.0 and candidate > 0.0 and candidate != ro["min_power_kw"]:
            continue
        if state.previous_ro_kw > 0.0 and candidate == 0.0 and state.previous_ro_kw > ro["min_power_kw"] + ramp_limit:
            continue

        bus = _allocate_bus(p_re, candidate, state.soc, state.throughput_kwh, dt_h, cfg)
        if bus["unmet_power_kw"] > 1e-9:
            continue
        ro_point = ro_operating_point(candidate, feed_temp_c, feed_tds_mg_l, cfg)
        tank_raw = state.tank_m3 + (ro_point["permeate_m3_h"] - water_demand_m3_h) * dt_h
        water_shortage = max(0.0, tank_cfg["reserve_min_m3"] - tank_raw)
        if water_shortage > 1e-9 and not allow_shortage:
            continue
        if ro_point["permeate_tds_mg_l"] > ro["permeate_tds_limit_mg_l"]:
            continue
        tank_next = float(np.clip(tank_raw, 0.0, tank_cfg["capacity_m3"]))
        water_spill = max(0.0, tank_raw - tank_cfg["capacity_m3"])
        start_event = 1.0 if state.previous_ro_kw <= 0.0 and candidate > 0.0 else 0.0
        ramp_norm = abs(candidate - state.previous_ro_kw) / max(ro["max_power_kw"] - ro["min_power_kw"], 1.0)
        grid_term = bus["p_grid_kw"] / max(cfg["grid_backup"]["max_power_kw"], 1.0)
        stability_term = ramp_norm
        curtail_term = bus["p_curtail_kw"] / max(p_re, ro["design_power_kw"], 1.0)
        battery_term = (
            abs(bus["p_bess_kw"]) / bat["max_power_kw"]
            + abs(bus["soc_next"] - soc_target)
            + bus["p_bess_loss_kw"] / bat["max_power_kw"]
        )
        membrane_term = start_event + ramp_norm
        tank_term = (
            abs(tank_next - tank_cfg["target_m3"]) / tank_cfg["capacity_m3"]
            + 4.0 * max(0.0, tank_cfg["reserve_min_m3"] - tank_next) / tank_cfg["capacity_m3"]
            + water_spill / tank_cfg["capacity_m3"]
        )
        sec_term = ro_point["sec_kwh_m3"] / 5.0 if candidate > 0 else 1.0
        objective = (
            weights["grid"] * grid_term
            + weights["stability"] * stability_term
            + weights["curtailment"] * curtail_term
            + weights["battery"] * battery_term
            + weights["membrane"] * membrane_term
            + weights["tank"] * tank_term
            + weights["sec"] * sec_term
        )
        if objective < best_objective - 1e-12:
            best_objective = objective
            best = {
                "p_ro_baseline_kw": _baseline_power(p_re, cfg),
                "p_ro_kw": float(candidate),
                **bus,
                **ro_point,
                "tank_next_m3": tank_next,
                "water_shortage_m3": float(water_shortage),
                "water_spill_m3": float(water_spill),
                "forecast_kw": float(forecast_used),
                "objective": float(objective),
            }

    if best is None:
        if not allow_shortage:
            raise RuntimeError("No feasible dispatch candidate; check configuration and initial state")
        candidate = 0.0
        bus = _allocate_bus(p_re, candidate, state.soc, state.throughput_kwh, dt_h, cfg)
        ro_point = ro_operating_point(candidate, feed_temp_c, feed_tds_mg_l, cfg)
        tank_raw = state.tank_m3 + (ro_point["permeate_m3_h"] - water_demand_m3_h) * dt_h
        water_shortage = max(0.0, tank_cfg["reserve_min_m3"] - tank_raw)
        tank_next = float(np.clip(tank_raw, 0.0, tank_cfg["capacity_m3"]))
        water_spill = max(0.0, tank_raw - tank_cfg["capacity_m3"])
        start_event = 1.0 if state.previous_ro_kw <= 0.0 and candidate > 0.0 else 0.0
        ramp_norm = abs(candidate - state.previous_ro_kw) / max(ro["max_power_kw"] - ro["min_power_kw"], 1.0)
        grid_term = bus["p_grid_kw"] / max(cfg["grid_backup"]["max_power_kw"], 1.0)
        curtail_term = bus["p_curtail_kw"] / max(p_re, ro["design_power_kw"], 1.0)
        battery_term = (
            abs(bus["p_bess_kw"]) / bat["max_power_kw"]
            + abs(bus["soc_next"] - soc_target)
            + bus["p_bess_loss_kw"] / bat["max_power_kw"]
        )
        membrane_term = start_event + ramp_norm
        tank_term = (
            abs(tank_next - tank_cfg["target_m3"]) / tank_cfg["capacity_m3"]
            + 4.0 * max(0.0, tank_cfg["reserve_min_m3"] - tank_next) / tank_cfg["capacity_m3"]
            + water_spill / tank_cfg["capacity_m3"]
        )
        sec_term = 1.0
        objective = (
            weights["grid"] * grid_term
            + weights["stability"] * ramp_norm
            + weights["curtailment"] * curtail_term
            + weights["battery"] * battery_term
            + weights["membrane"] * membrane_term
            + weights["tank"] * tank_term
            + weights["sec"] * sec_term
        )
        best = {
            "p_ro_baseline_kw": _baseline_power(p_re, cfg),
            "p_ro_kw": float(candidate),
            **bus,
            **ro_point,
            "tank_next_m3": tank_next,
            "water_shortage_m3": float(water_shortage),
            "water_spill_m3": float(water_spill),
            "forecast_kw": float(forecast_used),
            "objective": float(objective),
        }

    next_state = ControllerState(
        best["soc_next"], best["tank_next_m3"], best["p_ro_kw"], best["forecast_kw"], best["throughput_next_kwh"]
    )
    return best, next_state


def simulate_case(inputs: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    if len(inputs) < 2:
        raise ValueError("At least two input rows are required")
    dt_h = float(np.median(np.diff(inputs["time_s"].to_numpy()))) / 3600.0
    state = ControllerState(
        soc=cfg["battery"]["soc_initial"],
        tank_m3=cfg["water_tank"]["initial_m3"],
        previous_ro_kw=cfg["ro"]["design_power_kw"],
        forecast_kw=0.0,
        throughput_kwh=initial_battery_throughput(cfg),
    )
    nrmse = float(cfg["controller"].get("forecast_error_nrmse", 0.0))
    if nrmse > 0.0:
        rng = np.random.default_rng(int(cfg["controller"].get("forecast_error_seed", 9001)))
        capacity_total = cfg["pv"]["capacity_kw"] + cfg["wind"]["capacity_kw"]
        forecast_errors = rng.normal(0.0, nrmse * capacity_total, size=len(inputs))
    else:
        forecast_errors = np.zeros(len(inputs))
    rows: list[dict[str, float]] = []
    for idx, record in enumerate(inputs.itertuples(index=False)):
        p_pv = pv_power(record.irradiance_w_m2, record.ambient_temp_c, record.wind_speed_m_s, cfg)
        p_wind = wind_power(record.wind_speed_m_s, cfg, record.ambient_temp_c)
        p_available, p_usable, p_export_curtail = renewable_output(p_pv, p_wind, cfg)
        output, state = dispatch_step(
            p_re=p_usable,
            feed_temp_c=record.feed_temp_c,
            feed_tds_mg_l=record.feed_tds_mg_l,
            water_demand_m3_h=record.water_demand_m3_h,
            state=state,
            dt_h=dt_h,
            cfg=cfg,
            forecast_error_kw=float(forecast_errors[idx]),
        )
        rows.append({
            "time_s": float(record.time_s),
            "p_pv_kw": p_pv,
            "p_wind_kw": p_wind,
            "p_re_available_kw": p_available,
            "p_re_kw": p_usable,
            "p_export_curtail_kw": p_export_curtail,
            "feed_temp_c": float(record.feed_temp_c),
            "feed_tds_mg_l": float(record.feed_tds_mg_l),
            "water_demand_m3_h": float(record.water_demand_m3_h),
            **output,
        })
    return pd.DataFrame(rows)
