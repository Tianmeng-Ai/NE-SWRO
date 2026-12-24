"""
主仿真脚本
Main Simulation Script - 新能源耦合海水淡化处理系统集成仿真

集成光伏、风电、储能、海水淡化和功率管理模块, 
开展多场景仿真分析, 验证调度策略的有效性。
"""

import sys
import os
import json
import numpy as np
from pathlib import Path

# 添加模块路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from simulation_models.weather_data import generate_coastal_weather, generate_typical_day_weather
from simulation_models.pv_model import PVArray, PVParameters
from simulation_models.wind_model import WindTurbine, WindTurbineParameters
from simulation_models.battery_model import BatteryStorage, BatteryParameters
from simulation_models.ro_model import RODesalination, ROSystemParameters
from simulation_models.power_management import PowerManagementSystem, SystemConfig


def run_annual_simulation(save_results: bool = True) -> dict:
    """
    运行全年8760小时仿真
    
    Returns
    -------
    dict
        包含所有仿真结果和性能指标
    """
    print("=" * 60)
    print("新能源耦合海水淡化处理系统 - 全年仿真")
    print("=" * 60)
    
    # 1. 生成气象数据
    print("\n[1/6] 生成典型年气象数据...")
    weather = generate_coastal_weather(n_hours=8760, location="渤海湾沿海")
    
    # 2. 光伏出力仿真
    print("[2/6] 光伏阵列出力仿真...")
    pv_params = PVParameters(
        n_series=20, n_parallel=80,
        p_stc=333.0, noct=45.0
    )
    pv = PVArray(pv_params)
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    print(f"      光伏装机: {pv_params.total_capacity_kw:.0f} kW")
    print(f"      年发电量: {np.sum(p_pv)/1000:.1f} MWh")
    print(f"      容量因子: {np.mean(p_pv)/pv_params.total_capacity_kw:.2%}")
    
    # 3. 风电出力仿真
    print("[3/6] 风力发电出力仿真...")
    wt_params = WindTurbineParameters(
        rated_power=2000.0, n_turbines=3,
        rotor_diameter=90.0, hub_height=80.0
    )
    wt = WindTurbine(wt_params)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    print(f"      风电装机: {wt_params.total_capacity_kw:.0f} kW")
    print(f"      年发电量: {np.sum(p_wind)/1000:.1f} MWh")
    print(f"      容量因子: {np.mean(p_wind)/wt_params.total_capacity_kw:.2%}")
    
    # 4. 新能源总出力
    p_re = p_pv + p_wind
    print(f"\n      新能源总装机: {pv_params.total_capacity_kw + wt_params.total_capacity_kw:.0f} kW")
    print(f"      新能源总发电: {np.sum(p_re)/1000:.1f} MWh")
    
    # 5. 海水淡化系统 (恒定负荷基准)
    print("[4/6] 海水淡化系统基准仿真...")
    ro = RODesalination()
    ro_base = ro.simulate_constant_load(8760, weather.ambient_temp)
    print(f"      设计产水量: {ro.params.design_permeate_flow:.0f} m³/h")
    print(f"      平均比能耗: {np.mean(ro_base['sec']):.2f} kWh/m³")
    print(f"      年产水量: {np.sum(ro_base['permeate_flow']):.0f} m³")
    
    # 6. 功率调度仿真
    print("[5/6] 功率调度策略仿真...")
    
    # 系统配置
    sys_config = SystemConfig(
        ro_design_power=1500.0,
        ro_min_power=300.0,
        ro_max_power=1800.0,
        battery_capacity_kwh=5000.0,
        battery_max_power=2000.0,
        soc_target=0.5
    )
    
    pms = PowerManagementSystem(sys_config)
    
    # 三种调度策略对比
    soc_init = np.full(8760, 0.5)
    
    # 策略1: 规则基调度
    print("      策略1: 规则基调度...")
    p_ro_rule, p_bess_rule, p_curtail_rule = pms.rule_based_dispatch(p_pv, p_wind, soc_init)
    metrics_rule = pms.evaluate_performance(p_ro_rule, p_re, p_bess_rule, p_curtail_rule)
    
    # 策略2: 功率平滑调度
    print("      策略2: 功率平滑调度...")
    p_ro_smooth, p_bess_smooth, p_curtail_smooth = pms.power_smoothing_dispatch(p_pv, p_wind, soc_init)
    metrics_smooth = pms.evaluate_performance(p_ro_smooth, p_re, p_bess_smooth, p_curtail_smooth)
    
    # 策略3: 多目标优化调度
    print("      策略3: 多目标优化调度...")
    p_ro_mobj, p_bess_mobj, p_curtail_mobj = pms.multi_objective_dispatch(p_pv, p_wind, soc_init)
    metrics_mobj = pms.evaluate_performance(p_ro_mobj, p_re, p_bess_mobj, p_curtail_mobj)
    
    # 7. 输出结果
    print("\n[6/6] 仿真结果汇总")
    print("-" * 60)
    
    strategies = {
        '规则基调度': metrics_rule,
        '功率平滑调度': metrics_smooth,
        '多目标优化调度': metrics_mobj
    }
    
    for name, m in strategies.items():
        print(f"\n【{name}】")
        print(f"  功率波动抑制率: {m['fluctuation_suppression']:.2%}")
        print(f"  新能源利用率:   {m['re_utilization']:.2%}")
        print(f"  产水稳定性:     {m['stability_score']:.4f}")
        print(f"  产水功率CV:     {m['cv_ro']:.4f}")
        print(f"  储能吞吐量:     {m['bess_throughput_kwh']:.0f} kWh")
        print(f"  海淡总能耗:     {m['total_ro_energy_kwh']:.0f} kWh")
        print(f"  弃电量:         {m['total_curtail_kwh']:.0f} kWh")
    
    # 8. 保存结果
    results = {
        'system_config': {
            'pv_capacity_kw': pv_params.total_capacity_kw,
            'wind_capacity_kw': wt_params.total_capacity_kw,
            'battery_capacity_kwh': sys_config.battery_capacity_kwh,
            'battery_max_power_kw': sys_config.battery_max_power,
            'ro_design_power_kw': sys_config.ro_design_power,
        },
        'annual_generation': {
            'pv_mwh': float(np.sum(p_pv) / 1000),
            'wind_mwh': float(np.sum(p_wind) / 1000),
            'total_re_mwh': float(np.sum(p_re) / 1000),
        },
        'performance_metrics': {
            'rule_based': {k: float(v) if np.isfinite(v) else str(v) for k, v in metrics_rule.items()},
            'power_smoothing': {k: float(v) if np.isfinite(v) else str(v) for k, v in metrics_smooth.items()},
            'multi_objective': {k: float(v) if np.isfinite(v) else str(v) for k, v in metrics_mobj.items()},
        }
    }
    
    if save_results:
        base_dir = Path(__file__).parent
        results_dir = base_dir / "results"
        results_dir.mkdir(exist_ok=True)
        
        with open(results_dir / "simulation_results.json", 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\n结果已保存至: {results_dir / 'simulation_results.json'}")
    
    # 返回完整结果用于可视化
    results['timeseries'] = {
        'time': weather.time_hours.tolist(),
        'irradiance': weather.irradiance.tolist(),
        'wind_speed': weather.wind_speed.tolist(),
        'ambient_temp': weather.ambient_temp.tolist(),
        'p_pv': p_pv.tolist(),
        'p_wind': p_wind.tolist(),
        'p_re': p_re.tolist(),
        'p_ro_rule': p_ro_rule.tolist(),
        'p_ro_smooth': p_ro_smooth.tolist(),
        'p_ro_mobj': p_ro_mobj.tolist(),
        'p_bess_rule': p_bess_rule.tolist(),
        'p_bess_smooth': p_bess_smooth.tolist(),
        'p_bess_mobj': p_bess_mobj.tolist(),
        'p_curtail_rule': p_curtail_rule.tolist(),
    }
    
    return results


def run_scenario_analysis(save_results: bool = True) -> dict:
    """
    运行典型场景分析 (极端工况)
    
    场景1: 夏季晴天 - 光伏出力充足
    场景2: 夏季多云 - 光伏波动大
    场景3: 冬季晴天 - 光伏出力低
    场景4: 极端大风 - 风电波动剧烈
    场景5: 连续阴天 - 新能源严重不足
    """
    print("\n" + "=" * 60)
    print("典型场景分析 (24小时详细仿真, 1分钟级)")
    print("=" * 60)
    
    scenarios = {
        "夏季晴天": "summer_clear",
        "夏季多云": "summer_cloudy",
        "冬季晴天": "winter_clear",
        "过渡季节": "transition_day",
        "极端大风": "extreme_gusty"
    }
    
    all_results = {}
    
    for name, day_type in scenarios.items():
        print(f"\n--- 场景: {name} ({day_type}) ---")
        
        weather = generate_typical_day_weather(day_type, n_points=1440)
        
        pv = PVArray()
        wt = WindTurbine()
        
        p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
        v_hub = wt.wind_shear_correction(weather.wind_speed)
        p_wind = wt.total_power(v_hub)
        p_re = p_pv + p_wind
        
        pms = PowerManagementSystem()
        soc = np.full(1440, 0.5)
        
        p_ro, p_bess, p_curtail = pms.power_smoothing_dispatch(p_pv, p_wind, soc)
        metrics = pms.evaluate_performance(p_ro, p_re, p_bess, p_curtail)
        
        print(f"  新能源平均出力: {np.mean(p_re):.1f} kW")
        print(f"  新能源峰值:     {np.max(p_re):.1f} kW")
        print(f"  海淡平均功率:   {np.mean(p_ro[p_ro>0]):.1f} kW" if np.any(p_ro>0) else "  海淡停机")
        print(f"  功率波动抑制:   {metrics['fluctuation_suppression']:.2%}")
        print(f"  新能源利用率:   {metrics['re_utilization']:.2%}")
        
        all_results[name] = {
            'weather': weather,
            'p_pv': p_pv,
            'p_wind': p_wind,
            'p_re': p_re,
            'p_ro': p_ro,
            'p_bess': p_bess,
            'p_curtail': p_curtail,
            'metrics': metrics
        }
    
    if save_results:
        base_dir = Path(__file__).parent
        results_dir = base_dir / "results"
        results_dir.mkdir(exist_ok=True)
        
        scenario_summary = {}
        for name, res in all_results.items():
            m = res['metrics']
            scenario_summary[name] = {
                're_avg_kw': float(np.mean(res['p_re'])),
                're_max_kw': float(np.max(res['p_re'])),
                'fluctuation_suppression': float(m['fluctuation_suppression']),
                're_utilization': float(m['re_utilization']),
                'stability_score': float(m['stability_score']),
            }
        
        with open(results_dir / "scenario_results.json", 'w', encoding='utf-8') as f:
            json.dump(scenario_summary, f, ensure_ascii=False, indent=2)
    
    return all_results


if __name__ == "__main__":
    print("新能源耦合海水淡化处理仿真系统 v1.0")
    print("基于计划任务书专题2: 可再生能源耦合的海水处理及智能控制技术研究\n")
    
    # 全年仿真
    annual_results = run_annual_simulation(save_results=True)
    
    # 典型场景分析
    scenario_results = run_scenario_analysis(save_results=True)
    
    print("\n" + "=" * 60)
    print("仿真完成! 所有结果已保存至 results/ 目录")
    print("=" * 60)
