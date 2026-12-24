"""
图形生成脚本
Figure Generation Script - 生成论文级技术图表

生成以下图表:
1. 全年气象数据分布
2. 新能源出力特性
3. 三种调度策略对比
4. 典型日详细运行曲线
5. 性能指标雷达图
6. 储能SOC变化曲线
"""

import sys
import os
import numpy as np
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.patches import FancyBboxPatch
from matplotlib import rcParams

# 设置中文字体和学术风格
rcParams['font.sans-serif'] = ['Arial Unicode MS', 'SimHei', 'DejaVu Sans']
rcParams['axes.unicode_minus'] = False
rcParams['figure.dpi'] = 150
rcParams['savefig.dpi'] = 300
rcParams['font.size'] = 10
rcParams['axes.labelsize'] = 11
rcParams['axes.titlesize'] = 12
rcParams['legend.fontsize'] = 9

from simulation_models.weather_data import generate_coastal_weather, generate_typical_day_weather
from simulation_models.pv_model import PVArray, PVParameters
from simulation_models.wind_model import WindTurbine, WindTurbineParameters
from simulation_models.battery_model import BatteryStorage, BatteryParameters
from simulation_models.ro_model import RODesalination, ROSystemParameters
from simulation_models.power_management import PowerManagementSystem, SystemConfig


FIGURES_DIR = Path(__file__).parent / "figures"
FIGURES_DIR.mkdir(exist_ok=True)


def fig01_weather_annual():
    """图1: 全年气象数据分布"""
    weather = generate_coastal_weather()
    
    fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    fig.suptitle('图1  典型年气象数据分布（渤海湾沿海）', fontsize=14, fontweight='bold')
    
    t = weather.time_hours
    
    # 辐照度
    axes[0].fill_between(t, weather.irradiance, alpha=0.3, color='#FF8C00')
    axes[0].plot(t, weather.irradiance, color='#FF8C00', linewidth=0.3)
    axes[0].set_ylabel('太阳辐照度 (W/m²)')
    axes[0].set_ylim(0, 1200)
    axes[0].grid(True, alpha=0.3)
    
    # 温度
    axes[1].plot(t, weather.ambient_temp, color='#DC143C', linewidth=0.3)
    axes[1].axhline(y=0, color='blue', linestyle='--', alpha=0.5, linewidth=0.8)
    axes[1].set_ylabel('环境温度 (°C)')
    axes[1].grid(True, alpha=0.3)
    
    # 风速
    axes[2].fill_between(t, weather.wind_speed, alpha=0.3, color='#4169E1')
    axes[2].plot(t, weather.wind_speed, color='#4169E1', linewidth=0.3)
    axes[2].set_ylabel('风速 (m/s)')
    axes[2].set_xlabel('时间 (h)')
    axes[2].grid(True, alpha=0.3)
    
    # 月份标注
    months = ['1月', '2月', '3月', '4月', '5月', '6月',
              '7月', '8月', '9月', '10月', '11月', '12月']
    month_hours = [m * 730 for m in range(12)]
    axes[2].set_xticks(month_hours)
    axes[2].set_xticklabels(months)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig01_weather_annual.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图1: 全年气象数据分布")


def fig02_renewable_output():
    """图2: 新能源出力特性"""
    weather = generate_coastal_weather()
    
    pv = PVArray(PVParameters(n_series=20, n_parallel=80))
    wt = WindTurbine(WindTurbineParameters(rated_power=2000, n_turbines=3))
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    p_re = p_pv + p_wind
    
    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)
    fig.suptitle('图2  新能源出力特性（全年）', fontsize=14, fontweight='bold')
    
    t = weather.time_hours
    
    axes[0].fill_between(t, p_pv, alpha=0.4, color='#FF8C00', label='光伏出力')
    axes[0].plot(t, p_pv, color='#FF8C00', linewidth=0.3)
    axes[0].set_ylabel('光伏功率 (kW)')
    axes[0].legend(loc='upper right')
    axes[0].grid(True, alpha=0.3)
    axes[0].set_ylim(0, None)
    
    axes[1].fill_between(t, p_wind, alpha=0.4, color='#4169E1', label='风电出力')
    axes[1].plot(t, p_wind, color='#4169E1', linewidth=0.3)
    axes[1].set_ylabel('风电功率 (kW)')
    axes[1].legend(loc='upper right')
    axes[1].grid(True, alpha=0.3)
    axes[1].set_ylim(0, None)
    
    axes[2].fill_between(t, p_pv, alpha=0.3, color='#FF8C00', label='光伏')
    axes[2].fill_between(t, p_pv, p_pv + p_wind, alpha=0.3, color='#4169E1', label='风电')
    axes[2].axhline(y=1500, color='red', linestyle='--', linewidth=1.5, label='海淡设计功率')
    axes[2].plot(t, p_re, color='#2E8B57', linewidth=0.5, label='新能源总出力')
    axes[2].set_ylabel('功率 (kW)')
    axes[2].set_xlabel('时间 (h)')
    axes[2].legend(loc='upper right')
    axes[2].grid(True, alpha=0.3)
    axes[2].set_ylim(0, None)
    
    months = ['1月', '2月', '3月', '4月', '5月', '6月',
              '7月', '8月', '9月', '10月', '11月', '12月']
    axes[2].set_xticks([m * 730 for m in range(12)])
    axes[2].set_xticklabels(months)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig02_renewable_output.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图2: 新能源出力特性")


def fig03_dispatch_comparison():
    """图3: 三种调度策略对比 (典型周)"""
    weather = generate_coastal_weather()
    
    pv = PVArray(PVParameters(n_series=20, n_parallel=80))
    wt = WindTurbine(WindTurbineParameters(rated_power=2000, n_turbines=3))
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    
    pms = PowerManagementSystem()
    soc = np.full(8760, 0.5)
    
    p_ro_rule, p_bess_rule, _ = pms.rule_based_dispatch(p_pv, p_wind, soc)
    p_ro_smooth, p_bess_smooth, _ = pms.power_smoothing_dispatch(p_pv, p_wind, soc)
    p_ro_mobj, p_bess_mobj, _ = pms.multi_objective_dispatch(p_pv, p_wind, soc)
    
    # 选取第7天~第14天 (典型周)
    start, end = 168, 336
    
    fig, axes = plt.subplots(4, 1, figsize=(14, 12), sharex=True)
    fig.suptitle('图3  三种调度策略对比（典型周运行曲线）', fontsize=14, fontweight='bold')
    
    t = weather.time_hours[start:end]
    
    # 新能源总出力
    p_re = p_pv + p_wind
    axes[0].fill_between(t, p_pv[start:end], alpha=0.3, color='#FF8C00', label='光伏')
    axes[0].fill_between(t, p_pv[start:end], p_re[start:end], alpha=0.3, color='#4169E1', label='风电')
    axes[0].axhline(y=1500, color='red', linestyle='--', linewidth=1, alpha=0.7, label='设计功率')
    axes[0].set_ylabel('新能源出力 (kW)')
    axes[0].legend(loc='upper right', ncol=3)
    axes[0].grid(True, alpha=0.3)
    axes[0].set_title('(a) 新能源总出力', fontsize=11)
    
    # 策略1: 规则基调度
    axes[1].plot(t, p_ro_rule[start:end], color='#DC143C', linewidth=1.2, label='规则基调度')
    axes[1].axhline(y=1500, color='gray', linestyle='--', linewidth=0.8, alpha=0.5)
    axes[1].set_ylabel('海淡功率 (kW)')
    axes[1].legend(loc='upper right')
    axes[1].grid(True, alpha=0.3)
    axes[1].set_title('(b) 规则基调度', fontsize=11)
    
    # 策略2: 功率平滑调度
    axes[2].plot(t, p_ro_smooth[start:end], color='#2E8B57', linewidth=1.2, label='功率平滑调度')
    axes[2].axhline(y=1500, color='gray', linestyle='--', linewidth=0.8, alpha=0.5)
    axes[2].set_ylabel('海淡功率 (kW)')
    axes[2].legend(loc='upper right')
    axes[2].grid(True, alpha=0.3)
    axes[2].set_title('(c) 功率平滑调度', fontsize=11)
    
    # 策略3: 多目标优化调度
    axes[3].plot(t, p_ro_mobj[start:end], color='#8B008B', linewidth=1.2, label='多目标优化调度')
    axes[3].axhline(y=1500, color='gray', linestyle='--', linewidth=0.8, alpha=0.5)
    axes[3].set_ylabel('海淡功率 (kW)')
    axes[3].set_xlabel('时间 (h)')
    axes[3].legend(loc='upper right')
    axes[3].grid(True, alpha=0.3)
    axes[3].set_title('(d) 多目标优化调度', fontsize=11)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig03_dispatch_comparison.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图3: 三种调度策略对比")


def fig04_typical_day_detail():
    """图4: 典型日详细运行曲线 (夏季晴天)"""
    weather = generate_typical_day_weather("summer_clear", n_points=1440)
    
    pv = PVArray()
    wt = WindTurbine()
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    p_re = p_pv + p_wind
    
    # 每分钟数据, 聚合到10分钟用于显示
    step = 10
    t = weather.time_hours[::step]
    p_pv_10 = p_pv[::step]
    p_wind_10 = p_wind[::step]
    p_re_10 = p_re[::step]
    
    pms = PowerManagementSystem()
    soc = np.full(1440, 0.5)
    p_ro, p_bess, p_curtail = pms.power_smoothing_dispatch(p_pv, p_wind, soc)
    
    p_ro_10 = p_ro[::step]
    p_bess_10 = p_bess[::step]
    
    # 计算储能SOC
    battery = BatteryStorage(BatteryParameters(
        nominal_capacity_kwh=5000, rated_power_kw=2000,
        soc_init=0.5
    ))
    soc_result = battery.simulate_series(p_bess, dt=1/60)  # 1分钟步长
    soc_10 = soc_result['soc'][::step]
    
    fig, axes = plt.subplots(4, 1, figsize=(13, 11), sharex=True)
    fig.suptitle('图4  夏季晴天典型日系统详细运行曲线', fontsize=14, fontweight='bold')
    
    # 新能源出力
    axes[0].fill_between(t, p_pv_10, alpha=0.4, color='#FF8C00', label='光伏出力')
    axes[0].fill_between(t, p_pv_10, p_re_10, alpha=0.4, color='#4169E1', label='风电出力')
    axes[0].axhline(y=1500, color='red', linestyle='--', linewidth=1, alpha=0.7, label='海淡设计功率')
    axes[0].set_ylabel('功率 (kW)')
    axes[0].legend(loc='upper left', ncol=3)
    axes[0].grid(True, alpha=0.3)
    axes[0].set_title('(a) 新能源出力与海淡设计功率', fontsize=11)
    
    # 海淡负荷功率
    axes[1].plot(t, p_ro_10, color='#2E8B57', linewidth=1.5, label='海淡实际功率')
    axes[1].axhline(y=1500, color='red', linestyle='--', linewidth=0.8, alpha=0.5)
    axes[1].axhline(y=300, color='orange', linestyle='--', linewidth=0.8, alpha=0.5, label='最低运行功率')
    axes[1].set_ylabel('功率 (kW)')
    axes[1].legend(loc='upper left')
    axes[1].grid(True, alpha=0.3)
    axes[1].set_title('(b) 海水淡化系统负荷功率', fontsize=11)
    
    # 储能功率
    colors_bess = ['#DC143C' if p < 0 else '#2E8B57' for p in p_bess_10]
    axes[2].bar(t, p_bess_10, width=0.1, color=colors_bess, alpha=0.7)
    axes[2].axhline(y=0, color='black', linewidth=0.5)
    axes[2].set_ylabel('储能功率 (kW)')
    axes[2].set_xlabel('时间 (h)')
    axes[2].grid(True, alpha=0.3)
    axes[2].set_title('(c) 储能系统充放电功率', fontsize=11)
    
    # SOC
    axes[3].plot(t, soc_10, color='#8B008B', linewidth=1.5, label='SOC')
    axes[3].axhline(y=0.9, color='red', linestyle='--', linewidth=0.8, alpha=0.5)
    axes[3].axhline(y=0.1, color='red', linestyle='--', linewidth=0.8, alpha=0.5)
    axes[3].fill_between(t, 0.1, soc_10, alpha=0.2, color='#8B008B')
    axes[3].set_ylabel('SOC')
    axes[3].set_xlabel('时间 (h)')
    axes[3].set_ylim(0, 1)
    axes[3].legend(loc='upper left')
    axes[3].grid(True, alpha=0.3)
    axes[3].set_title('(d) 储能系统SOC变化', fontsize=11)
    
    axes[3].set_xticks(range(0, 25, 2))
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig04_typical_day_detail.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图4: 典型日详细运行曲线")


def fig05_performance_radar():
    """图5: 性能指标雷达图"""
    weather = generate_coastal_weather()
    
    pv = PVArray(PVParameters(n_series=20, n_parallel=80))
    wt = WindTurbine(WindTurbineParameters(rated_power=2000, n_turbines=3))
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    p_re = p_pv + p_wind
    
    pms = PowerManagementSystem()
    soc = np.full(8760, 0.5)
    
    p_ro_rule, p_bess_rule, p_curtail_rule = pms.rule_based_dispatch(p_pv, p_wind, soc)
    p_ro_smooth, p_bess_smooth, p_curtail_smooth = pms.power_smoothing_dispatch(p_pv, p_wind, soc)
    p_ro_mobj, p_bess_mobj, p_curtail_mobj = pms.multi_objective_dispatch(p_pv, p_wind, soc)
    
    m_rule = pms.evaluate_performance(p_ro_rule, p_re, p_bess_rule, p_curtail_rule)
    m_smooth = pms.evaluate_performance(p_ro_smooth, p_re, p_bess_smooth, p_curtail_smooth)
    m_mobj = pms.evaluate_performance(p_ro_mobj, p_re, p_bess_mobj, p_curtail_mobj)
    
    # 雷达图指标
    labels = ['波动抑制率', '新能源\n利用率', '产水\n稳定性', '负荷\n跟随率', '综合\n评分']
    
    def get_scores(m):
        return [
            m['fluctuation_suppression'],
            m['re_utilization'],
            m['stability_score'],
            m['load_following'],
            (m['fluctuation_suppression'] + m['re_utilization'] + 
             m['stability_score'] + m['load_following']) / 4
        ]
    
    scores_rule = get_scores(m_rule)
    scores_smooth = get_scores(m_smooth)
    scores_mobj = get_scores(m_mobj)
    
    angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    angles += angles[:1]  # 闭合
    
    scores_rule += scores_rule[:1]
    scores_smooth += scores_smooth[:1]
    scores_mobj += scores_mobj[:1]
    
    fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(polar=True))
    fig.suptitle('图5  三种调度策略性能指标雷达图', fontsize=14, fontweight='bold', y=0.98)
    
    ax.plot(angles, scores_rule, 'o-', color='#DC143C', linewidth=2, label='规则基调度')
    ax.fill(angles, scores_rule, alpha=0.15, color='#DC143C')
    
    ax.plot(angles, scores_smooth, 's-', color='#2E8B57', linewidth=2, label='功率平滑调度')
    ax.fill(angles, scores_smooth, alpha=0.15, color='#2E8B57')
    
    ax.plot(angles, scores_mobj, '^-', color='#8B008B', linewidth=2, label='多目标优化调度')
    ax.fill(angles, scores_mobj, alpha=0.15, color='#8B008B')
    
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(labels, fontsize=11)
    ax.set_ylim(0, 1)
    ax.set_yticks([0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_yticklabels(['0.2', '0.4', '0.6', '0.8', '1.0'], fontsize=8)
    ax.legend(loc='lower right', bbox_to_anchor=(1.15, -0.05))
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig05_performance_radar.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图5: 性能指标雷达图")


def fig06_soc_comparison():
    """图6: 储能SOC变化对比"""
    weather = generate_coastal_weather()
    
    pv = PVArray(PVParameters(n_series=20, n_parallel=80))
    wt = WindTurbine(WindTurbineParameters(rated_power=2000, n_turbines=3))
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    
    pms = PowerManagementSystem()
    soc = np.full(8760, 0.5)
    
    # 三种策略的储能功率
    _, p_bess_rule, _ = pms.rule_based_dispatch(p_pv, p_wind, soc)
    _, p_bess_smooth, _ = pms.power_smoothing_dispatch(p_pv, p_wind, soc)
    _, p_bess_mobj, _ = pms.multi_objective_dispatch(p_pv, p_wind, soc)
    
    # 模拟SOC
    bat = BatteryStorage(BatteryParameters(nominal_capacity_kwh=5000, rated_power_kw=2000, soc_init=0.5))
    soc_rule = bat.simulate_series(p_bess_rule)['soc']
    bat.reset(0.5)
    soc_smooth = bat.simulate_series(p_bess_smooth)['soc']
    bat.reset(0.5)
    soc_mobj = bat.simulate_series(p_bess_mobj)['soc']
    
    fig, ax = plt.subplots(figsize=(14, 5))
    fig.suptitle('图6  储能系统SOC全年变化对比', fontsize=14, fontweight='bold')
    
    t = weather.time_hours
    
    ax.plot(t, soc_rule, color='#DC143C', linewidth=0.5, alpha=0.7, label='规则基调度')
    ax.plot(t, soc_smooth, color='#2E8B57', linewidth=0.5, alpha=0.7, label='功率平滑调度')
    ax.plot(t, soc_mobj, color='#8B008B', linewidth=0.5, alpha=0.7, label='多目标优化调度')
    
    ax.axhline(y=0.9, color='gray', linestyle='--', linewidth=0.8, alpha=0.5)
    ax.axhline(y=0.1, color='gray', linestyle='--', linewidth=0.8, alpha=0.5)
    ax.axhline(y=0.5, color='gray', linestyle=':', linewidth=0.5, alpha=0.3)
    
    ax.set_ylabel('SOC')
    ax.set_xlabel('时间 (h)')
    ax.set_ylim(0, 1)
    ax.legend(loc='upper right')
    ax.grid(True, alpha=0.3)
    
    months = ['1月', '2月', '3月', '4月', '5月', '6月',
              '7月', '8月', '9月', '10月', '11月', '12月']
    ax.set_xticks([m * 730 for m in range(12)])
    ax.set_xticklabels(months)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig06_soc_comparison.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图6: 储能SOC变化对比")


def fig07_scenario_comparison():
    """图7: 典型场景分析对比"""
    scenarios = {
        "夏季晴天": "summer_clear",
        "夏季多云": "summer_cloudy",
        "冬季晴天": "winter_clear",
        "极端大风": "extreme_gusty"
    }
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('图7  典型场景新能源出力与海淡负荷对比', fontsize=14, fontweight='bold')
    
    axes_flat = axes.flatten()
    
    for idx, (name, day_type) in enumerate(scenarios.items()):
        weather = generate_typical_day_weather(day_type, n_points=1440)
        
        pv = PVArray()
        wt = WindTurbine()
        
        p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
        v_hub = wt.wind_shear_correction(weather.wind_speed)
        p_wind = wt.total_power(v_hub)
        p_re = p_pv + p_wind
        
        pms = PowerManagementSystem()
        soc = np.full(1440, 0.5)
        p_ro, p_bess, _ = pms.power_smoothing_dispatch(p_pv, p_wind, soc)
        
        # 10分钟聚合
        step = 10
        t = weather.time_hours[::step]
        
        ax = axes_flat[idx]
        ax.fill_between(t, p_re[::step], alpha=0.3, color='#4169E1', label='新能源出力')
        ax.plot(t, p_ro[::step], color='#DC143C', linewidth=1.2, label='海淡功率')
        ax.axhline(y=1500, color='gray', linestyle='--', linewidth=0.8, alpha=0.5)
        ax.set_title(f'({chr(97+idx)}) {name}', fontsize=11)
        ax.set_xlabel('时间 (h)')
        ax.set_ylabel('功率 (kW)')
        ax.set_xlim(0, 24)
        ax.grid(True, alpha=0.3)
        if idx == 0:
            ax.legend(loc='upper left', fontsize=9)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig07_scenario_comparison.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图7: 典型场景分析对比")


def fig08_monthly_statistics():
    """图8: 月度统计分析"""
    weather = generate_coastal_weather()
    
    pv = PVArray(PVParameters(n_series=20, n_parallel=80))
    wt = WindTurbine(WindTurbineParameters(rated_power=2000, n_turbines=3))
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wind = wt.total_power(v_hub)
    p_re = p_pv + p_wind
    
    # 月度统计
    month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    month_labels = ['1月', '2月', '3月', '4月', '5月', '6月',
                    '7月', '8月', '9月', '10月', '11月', '12月']
    
    pv_monthly = []
    wind_monthly = []
    re_monthly = []
    
    start = 0
    for days in month_days:
        end = start + days * 24
        pv_monthly.append(np.sum(p_pv[start:end]) / 1000)  # MWh
        wind_monthly.append(np.sum(p_wind[start:end]) / 1000)
        re_monthly.append(np.sum(p_re[start:end]) / 1000)
        start = end
    
    fig, ax = plt.subplots(figsize=(12, 6))
    fig.suptitle('图8  新能源月度发电量统计', fontsize=14, fontweight='bold')
    
    x = np.arange(12)
    width = 0.25
    
    bars1 = ax.bar(x - width, pv_monthly, width, color='#FF8C00', alpha=0.8, label='光伏发电')
    bars2 = ax.bar(x, wind_monthly, width, color='#4169E1', alpha=0.8, label='风力发电')
    bars3 = ax.bar(x + width, re_monthly, width, color='#2E8B57', alpha=0.8, label='新能源合计')
    
    ax.set_xlabel('月份')
    ax.set_ylabel('发电量 (MWh)')
    ax.set_xticks(x)
    ax.set_xticklabels(month_labels)
    ax.legend()
    ax.grid(True, alpha=0.3, axis='y')
    
    # 在柱上标注数值
    for bar in bars3:
        height = bar.get_height()
        ax.annotate(f'{height:.0f}',
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 3), textcoords="offset points",
                    ha='center', va='bottom', fontsize=7)
    
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / 'fig08_monthly_statistics.png', bbox_inches='tight')
    plt.close()
    print("  ✓ 图8: 月度统计分析")


def generate_all_figures():
    """生成所有图表"""
    print("=" * 50)
    print("开始生成技术图表...")
    print("=" * 50)
    
    fig01_weather_annual()
    fig02_renewable_output()
    fig03_dispatch_comparison()
    fig04_typical_day_detail()
    fig05_performance_radar()
    fig06_soc_comparison()
    fig07_scenario_comparison()
    fig08_monthly_statistics()
    
    print("\n" + "=" * 50)
    print(f"所有图表已保存至: {FIGURES_DIR}")
    print("=" * 50)


if __name__ == "__main__":
    generate_all_figures()
