"""Indicative electrical energy-cost accounting (provisional, pending Q1)."""

from __future__ import annotations


def evaluate_economics(metrics: dict, cfg: dict) -> dict:
    eco = cfg["economics"]
    grid_cost = metrics["grid_energy_kwh"] * eco["grid_tariff_cny_per_kwh"]
    curtail_cost = metrics["curtailment_kwh"] * eco["curtailment_penalty_cny_per_kwh"]
    degradation_cost = metrics["battery_throughput_kwh"] * eco["battery_degradation_cost_cny_per_kwh_throughput"]
    total = grid_cost + curtail_cost + degradation_cost
    water = max(metrics["water_production_m3"], 1e-9)
    return {
        "status": eco["status"],
        "currency": eco["currency"],
        "scope_note": "仅电气侧购电/弃电/储能损耗分项测算；综合能耗率与吨水费用主体属技经口径，待Q1确认",
        "grid_purchase_cost": float(grid_cost),
        "curtailment_assessed_cost": float(curtail_cost),
        "battery_degradation_cost": float(degradation_cost),
        "total_energy_related_cost": float(total),
        "energy_related_cost_per_m3": float(total / water),
        "assumptions": {
            "grid_tariff_cny_per_kwh": eco["grid_tariff_cny_per_kwh"],
            "curtailment_penalty_cny_per_kwh": eco["curtailment_penalty_cny_per_kwh"],
            "battery_degradation_cost_cny_per_kwh_throughput": eco["battery_degradation_cost_cny_per_kwh_throughput"],
        },
    }
