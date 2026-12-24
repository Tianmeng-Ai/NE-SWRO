from __future__ import annotations

import copy
import unittest

import numpy as np
import pandas as pd

from acceptance.characteristics import validate_input_frame
from acceptance.config import load_config
from acceptance.forecast import evaluate_forecast
from acceptance.metrics import evaluate_case
from acceptance.model import pv_power, simulate_case, wind_power
from acceptance.robustness import deep_update, run_robustness
from acceptance.scenarios import SCENARIOS, generate_scenario


class AcceptanceModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()

    def test_every_scenario_meets_acceptance(self):
        for name in SCENARIOS:
            with self.subTest(scenario=name):
                result = simulate_case(generate_scenario(name, self.config), self.config)
                summary = evaluate_case(result, self.config, name)
                self.assertEqual(summary["status"], "PASS", summary)
                self.assertGreaterEqual(summary["metrics"]["cv_suppression"], 0.20)
                self.assertGreaterEqual(summary["metrics"]["ramp_suppression"], 0.20)
                self.assertIn("electrical_screening", summary["metrics"])

    def test_power_balance_is_machine_precision(self):
        result = simulate_case(generate_scenario("extreme_cutout", self.config), self.config)
        self.assertLessEqual(
            float(result["power_balance_residual_kw"].abs().max()),
            self.config["acceptance"]["power_balance_tolerance_kw"],
        )

    def test_export_limit_and_no_reverse_flow(self):
        for name in SCENARIOS:
            result = simulate_case(generate_scenario(name, self.config), self.config)
            limit = self.config["grid_connection"]["pcc_export_limit_kw"]
            self.assertLessEqual(float(result["p_re_kw"].max()), limit + 1e-6)
            self.assertGreaterEqual(float(result["p_grid_kw"].min()), -1e-9)
            self.assertTrue(np.allclose(
                result["p_re_available_kw"],
                result["p_re_kw"] + result["p_export_curtail_kw"],
                atol=1e-6,
            ))

    def test_inverter_clipping_and_wind_density(self):
        cfg = self.config
        self.assertLessEqual(pv_power(2000.0, 25.0, 5.0, cfg), cfg["pv"]["inverter_rated_kw"] + 1e-9)
        self.assertEqual(pv_power(0.0, 25.0, 5.0, cfg), 0.0)
        self.assertEqual(wind_power(30.0, cfg, 20.0), 0.0)
        cold = wind_power(10.0, cfg, 0.0)
        warm = wind_power(10.0, cfg, 35.0)
        self.assertGreater(cold, warm)
        self.assertLessEqual(cold, cfg["wind"]["capacity_kw"] + 1e-9)

    def test_battery_loss_soh_and_aux_accounting(self):
        result = simulate_case(generate_scenario("summer_cloudy", self.config), self.config)
        self.assertTrue((result["p_bess_aux_kw"] >= 0).all())
        self.assertTrue((result["p_bess_loss_kw"] >= 0).all())
        self.assertTrue((np.diff(result["throughput_next_kwh"]) >= -1e-9).all())
        self.assertTrue((np.diff(result["soh_next"]) <= 1e-12).all())
        self.assertLessEqual(float(result["soh_next"].min()), 1.0 + 1e-12)
        self.assertGreaterEqual(float(result["soh_next"].min()), self.config["acceptance"]["minimum_soh"] - 1e-9)

    def test_minute_hour_mismatch_cannot_recur(self):
        data = generate_scenario("summer_cloudy", self.config)
        self.assertEqual(float(data["time_s"].iloc[1] - data["time_s"].iloc[0]), self.config["scenario_sample_time_s"])

    def test_input_validation_rejects_bad_frames(self):
        good = generate_scenario("summer_clear", self.config)
        self.assertTrue(validate_input_frame(good)["valid"])
        missing = good.drop(columns=["wind_speed_m_s"])
        self.assertFalse(validate_input_frame(missing)["valid"])
        reversed_time = good.copy()
        reversed_time["time_s"] = reversed_time["time_s"].iloc[::-1].to_numpy()
        self.assertFalse(validate_input_frame(reversed_time)["valid"])

    def test_forecast_metrics_are_reported(self):
        inputs = generate_scenario("summer_cloudy", self.config)
        evaluation = evaluate_forecast(inputs, self.config)
        one_step = evaluation["horizon_metrics"]["1_step"]["metrics"]
        self.assertGreater(one_step["rmse_kw"], 0.0)
        self.assertLess(one_step["nrmse"], 1.0)
        self.assertEqual(len(evaluation["alpha_sensitivity_one_step"]), 5)

    def test_robustness_handles_islanding_without_crashing(self):
        case_cfg = deep_update(self.config, {"grid_backup": {"enabled": False}, "allow_shortage": True})
        inputs = generate_scenario("summer_cloudy", case_cfg)
        inputs["irradiance_w_m2"] = inputs["irradiance_w_m2"] * 0.15
        result = simulate_case(inputs, case_cfg)
        summary = evaluate_case(result, case_cfg, "island_test", apply_grid_share_check=False)
        self.assertIn("water_shortage_volume_m3", summary["metrics"])
        self.assertLessEqual(float(result["power_balance_residual_kw"].abs().max()), 1e-6)
        report = run_robustness(self.config)
        self.assertTrue(any(item["case"] == "battery_aged_soh80" for item in report["cases"]))


if __name__ == "__main__":
    unittest.main()
