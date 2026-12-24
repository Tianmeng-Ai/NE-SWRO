"""
功率管理与调度策略模块
Power Management and Scheduling Strategy Module

实现"新能源+储能+海水淡化"一体化协同调度, 包含三种调度策略:
1. 规则基调度 (Rule-Based Dispatch)
2. 功率平滑调度 (Power Smoothing Dispatch)  
3. 多目标优化调度 (Multi-Objective Optimization Dispatch)
"""

import numpy as np
from dataclasses import dataclass
from typing import Tuple


@dataclass
class SystemConfig:
    """系统配置参数"""
    # 功率基准
    ro_design_power: float = 1500.0      # 海水淡化设计功率 (kW)
    ro_min_power: float = 300.0          # 海水淡化最低运行功率 (kW)
    ro_max_power: float = 1800.0         # 海水淡化最大功率 (kW)
    
    # 储能参数
    battery_capacity_kwh: float = 5000.0  # 储能容量 (kWh)
    battery_max_power: float = 2000.0     # 储能最大功率 (kW)
    soc_min: float = 0.10
    soc_max: float = 0.90
    soc_target: float = 0.50             # 目标SOC
    
    # 调度参数
    power_smoothing_window: int = 6       # 功率平滑窗口 (小时)
    fluctuation_threshold: float = 0.15   # 功率波动阈值 (15%)
    
    # 电网参数 (如有备用)
    grid_available: bool = False          # 是否有电网备用
    grid_max_power: float = 1000.0        # 电网最大功率 (kW)


class PowerManagementSystem:
    """
    功率管理系统
    
    实现新能源出力与海水淡化负荷之间的功率平衡和调度优化。
    
    功率平衡方程:
    P_RE + P_grid = P_RO + P_BESS + P_loss
    
    其中:
    - P_RE: 新能源总出力 (PV + Wind)
    - P_grid: 电网功率 (正=取电, 负=馈电)
    - P_RO: 海水淡化系统功率
    - P_BESS: 储能功率 (正=充电, 负=放电)
    - P_loss: 系统损耗
    """
    
    def __init__(self, config: SystemConfig = None):
        self.config = config or SystemConfig()
    
    def rule_based_dispatch(self, p_pv: np.ndarray, p_wind: np.ndarray,
                             soc: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        规则基调度策略
        
        调度规则:
        1. 当P_RE > P_RO_design: 优先供给淡化系统, 余电充电
        2. 当P_RE < P_RO_design: 储能放电补充
        3. 当P_RE < P_RO_min: 降低淡化负荷或停机
        4. SOC过高时限制充电, SOC过低时限制放电
        
        Returns
        -------
        tuple
            (p_ro, p_bess, p_curtail) - 海淡功率、储能功率、弃电功率
        """
        cfg = self.config
        n = len(p_pv)
        p_re = p_pv + p_wind  # 新能源总出力
        
        p_ro = np.zeros(n)
        p_bess = np.zeros(n)
        p_curtail = np.zeros(n)
        
        soc_current = cfg.soc_target  # 初始SOC
        
        for i in range(n):
            p_avail = p_re[i]
            
            if p_avail >= cfg.ro_design_power:
                # 情况1: 新能源出力充足
                p_ro[i] = min(p_avail, cfg.ro_max_power)
                surplus = p_avail - p_ro[i]
                
                # 余电充储能
                if soc_current < cfg.soc_max:
                    charge_power = min(surplus, cfg.battery_max_power)
                    p_bess[i] = charge_power
                    soc_current += charge_power / cfg.battery_capacity_kwh
                    surplus -= charge_power
                
                # 弃电
                p_curtail[i] = max(surplus, 0)
                
            elif p_avail >= cfg.ro_min_power:
                # 情况2: 新能源出力部分满足
                p_ro[i] = p_avail
                
                # 尝试用储能补充
                deficit = cfg.ro_design_power - p_avail
                if soc_current > cfg.soc_min and deficit > 0:
                    discharge = min(deficit, cfg.battery_max_power)
                    discharge = min(discharge, 
                                   (soc_current - cfg.soc_min) * cfg.battery_capacity_kwh)
                    p_bess[i] = -discharge
                    p_ro[i] = min(p_avail + discharge, cfg.ro_max_power)
                    soc_current -= discharge / cfg.battery_capacity_kwh
                
            else:
                # 情况3: 新能源出力不足
                if soc_current > cfg.soc_min:
                    # 储能放电维持最低运行
                    deficit = cfg.ro_min_power - p_avail
                    discharge = min(deficit, cfg.battery_max_power)
                    discharge = min(discharge,
                                   (soc_current - cfg.soc_min) * cfg.battery_capacity_kwh)
                    p_bess[i] = -discharge
                    p_ro[i] = min(p_avail + discharge, cfg.ro_max_power)
                    soc_current -= discharge / cfg.battery_capacity_kwh
                    
                    if p_ro[i] < cfg.ro_min_power:
                        p_ro[i] = 0  # 无法维持最低运行, 停机
                else:
                    p_ro[i] = 0
                    p_bess[i] = 0
            
            soc_current = np.clip(soc_current, cfg.soc_min, cfg.soc_max)
        
        return p_ro, p_bess, p_curtail
    
    def power_smoothing_dispatch(self, p_pv: np.ndarray, p_wind: np.ndarray,
                                  soc: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        功率平滑调度策略
        
        核心思想: 利用储能系统平滑新能源出力波动, 使供给海水淡化系统的
        功率尽量稳定, 减小负荷功率波动。
        
        算法:
        1. 计算移动平均功率作为目标跟踪功率
        2. 利用储能吸收/释放差值功率
        3. 储能不足时调整目标功率
        """
        cfg = self.config
        n = len(p_pv)
        p_re = p_pv + p_wind
        
        # 移动平均平滑
        window = cfg.power_smoothing_window
        p_smooth = np.zeros(n)
        for i in range(n):
            start = max(0, i - window // 2)
            end = min(n, i + window // 2 + 1)
            p_smooth[i] = np.mean(p_re[start:end])
        
        # 限制平滑功率在淡化系统可接受范围内
        p_target = np.clip(p_smooth, cfg.ro_min_power, cfg.ro_max_power)
        
        p_ro = np.zeros(n)
        p_bess = np.zeros(n)
        p_curtail = np.zeros(n)
        
        soc_current = cfg.soc_target
        
        for i in range(n):
            p_diff = p_re[i] - p_target[i]
            
            if p_diff > 0:
                # 新能源出力高于目标, 优先供淡化, 余电充电
                p_ro[i] = p_target[i]
                surplus = p_diff
                
                if soc_current < cfg.soc_max:
                    charge = min(surplus, cfg.battery_max_power,
                                (cfg.soc_max - soc_current) * cfg.battery_capacity_kwh)
                    p_bess[i] = charge
                    soc_current += charge / cfg.battery_capacity_kwh
                    surplus -= charge
                
                p_curtail[i] = max(surplus, 0)
                
            elif p_diff < 0:
                # 新能源出力低于目标, 储能补充
                deficit = abs(p_diff)
                p_ro[i] = p_target[i]
                
                if soc_current > cfg.soc_min:
                    discharge = min(deficit, cfg.battery_max_power,
                                   (soc_current - cfg.soc_min) * cfg.battery_capacity_kwh)
                    p_bess[i] = -discharge
                    soc_current -= discharge / cfg.battery_capacity_kwh
                    actual_supply = p_re[i] + discharge
                    
                    if actual_supply < cfg.ro_min_power:
                        p_ro[i] = 0
                        p_bess[i] = 0
                    else:
                        p_ro[i] = min(actual_supply, cfg.ro_max_power)
                else:
                    # 储能不足, 降低淡化负荷
                    if p_re[i] >= cfg.ro_min_power:
                        p_ro[i] = p_re[i]
                    else:
                        p_ro[i] = 0
            
            else:
                p_ro[i] = p_target[i]
                p_bess[i] = 0
            
            soc_current = np.clip(soc_current, cfg.soc_min, cfg.soc_max)
        
        return p_ro, p_bess, p_curtail
    
    def multi_objective_dispatch(self, p_pv: np.ndarray, p_wind: np.ndarray,
                                  soc: np.ndarray,
                                  w_energy: float = 0.4,
                                  w_stability: float = 0.4,
                                  w_utilization: float = 0.2
                                  ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        多目标优化调度策略
        
        目标函数:
        min F = w1 * f_energy + w2 * f_stability + w3 * f_utilization
        
        f_energy: 最小化能耗 (系统总能耗)
        f_stability: 最大化产水稳定性 (最小化功率波动)
        f_utilization: 最大化新能源利用率 (最小化弃电)
        
        约束条件:
        - SOC_min <= SOC <= SOC_max
        - P_RO_min <= P_RO <= P_RO_max
        - P_BESS_min <= P_BESS <= P_BESS_max
        """
        cfg = self.config
        n = len(p_pv)
        p_re = p_pv + p_wind
        
        # 预计算: 未来N步的新能源出力预测 (简化: 用当前值)
        forecast_horizon = 4  # 小时
        
        p_ro = np.zeros(n)
        p_bess = np.zeros(n)
        p_curtail = np.zeros(n)
        
        soc_current = cfg.soc_target
        
        for i in range(n):
            # 获取未来窗口的出力预测
            end_idx = min(i + forecast_horizon, n)
            p_re_forecast = p_re[i:end_idx]
            p_re_avg = np.mean(p_re_forecast)
            p_re_std = np.std(p_re_forecast)
            
            # 优化决策
            # 1. 确定淡化系统目标功率
            if p_re[i] >= cfg.ro_design_power:
                # 出力充足, 按设计功率运行
                p_ro_target = cfg.ro_design_power
            elif p_re[i] >= cfg.ro_min_power:
                # 出力部分满足, 根据SOC和预测调整
                if p_re_std / max(p_re_avg, 1) > cfg.fluctuation_threshold:
                    # 波动较大, 降低目标以留出储能空间
                    p_ro_target = p_re_avg * 0.9
                else:
                    p_ro_target = p_re[i]
                
                # SOC影响: SOC低时降低目标
                soc_factor = (soc_current - cfg.soc_min) / (cfg.soc_max - cfg.soc_min)
                p_ro_target *= (0.7 + 0.3 * soc_factor)
            else:
                # 出力严重不足
                p_ro_target = 0
            
            p_ro_target = np.clip(p_ro_target, 0, cfg.ro_max_power)
            
            # 2. 功率平衡
            p_diff = p_re[i] - p_ro_target
            
            if p_diff > 0:
                # 余电充储能
                p_ro[i] = p_ro_target
                if soc_current < cfg.soc_max:
                    charge = min(p_diff, cfg.battery_max_power,
                                (cfg.soc_max - soc_current) * cfg.battery_capacity_kwh)
                    p_bess[i] = charge
                    soc_current += charge / cfg.battery_capacity_kwh
                    p_curtail[i] = max(p_diff - charge, 0)
                else:
                    p_curtail[i] = p_diff
            elif p_diff < 0:
                # 缺电, 储能补充
                deficit = abs(p_diff)
                if soc_current > cfg.soc_min:
                    discharge = min(deficit, cfg.battery_max_power,
                                   (soc_current - cfg.soc_min) * cfg.battery_capacity_kwh)
                    p_bess[i] = -discharge
                    soc_current -= discharge / cfg.battery_capacity_kwh
                    
                    available = p_re[i] + discharge
                    if available >= cfg.ro_min_power:
                        p_ro[i] = min(available, cfg.ro_max_power)
                    else:
                        p_ro[i] = 0
                else:
                    if p_re[i] >= cfg.ro_min_power:
                        p_ro[i] = p_re[i]
                    else:
                        p_ro[i] = 0
            else:
                p_ro[i] = p_ro_target
                p_bess[i] = 0
            
            soc_current = np.clip(soc_current, cfg.soc_min, cfg.soc_max)
        
        return p_ro, p_bess, p_curtail
    
    def evaluate_performance(self, p_ro: np.ndarray, p_re: np.ndarray,
                              p_bess: np.ndarray, p_curtail: np.ndarray,
                              dt: float = 1.0) -> dict:
        """
        评估调度策略性能
        
        Returns
        -------
        dict
            包含各项性能指标
        """
        cfg = self.config
        
        # 1. 功率波动抑制率
        p_re_total = p_re
        re_fluctuation = np.std(p_re_total) / max(np.mean(p_re_total), 1)
        ro_fluctuation = np.std(p_ro[p_ro > 0]) / max(np.mean(p_ro[p_ro > 0]), 1) if np.any(p_ro > 0) else 0
        fluctuation_suppression = max(0, (re_fluctuation - ro_fluctuation) / max(re_fluctuation, 0.001))
        
        # 2. 新能源利用率
        total_re = np.sum(p_re) * dt
        total_curtail = np.sum(p_curtail) * dt
        re_utilization = 1 - total_curtail / max(total_re, 1)
        
        # 3. 产水稳定性 (变异系数的倒数)
        ro_active = p_ro[p_ro > 0]
        if len(ro_active) > 0:
            cv_ro = np.std(ro_active) / max(np.mean(ro_active), 1)
            stability_score = 1 / (1 + cv_ro)  # 越稳定越接近1
        else:
            stability_score = 0
            cv_ro = float('inf')
        
        # 4. 储能利用率
        total_charge = np.sum(p_bess[p_bess > 0]) * dt
        total_discharge = np.sum(abs(p_bess[p_bess < 0])) * dt
        bess_throughput = total_charge + total_discharge
        
        # 5. 系统综合能耗
        total_ro_power = np.sum(p_ro) * dt
        total_ro_hours = np.sum(p_ro > 0) * dt
        
        # 6. 负荷跟随率
        if np.any(p_ro > 0):
            ro_mean = np.mean(p_ro[p_ro > 0])
            load_following = 1 - np.mean(np.abs(p_ro[p_ro > 0] - ro_mean) / ro_mean)
        else:
            load_following = 0
        
        return {
            'fluctuation_suppression': fluctuation_suppression,  # 功率波动抑制率
            're_utilization': re_utilization,                    # 新能源利用率
            'stability_score': stability_score,                  # 产水稳定性评分
            'cv_ro': cv_ro,                                      # 产水功率变异系数
            'bess_throughput_kwh': bess_throughput,              # 储能吞吐量
            'total_ro_energy_kwh': total_ro_power,               # 海淡总能耗
            'total_ro_hours_h': total_ro_hours,                  # 海淡运行小时数
            'load_following': load_following,                    # 负荷跟随率
            're_fluctuation_cv': re_fluctuation,                 # 新能源出力变异系数
            'total_curtail_kwh': total_curtail,                  # 总弃电量
        }


if __name__ == "__main__":
    # 测试调度策略
    n = 100
    rng = np.random.default_rng(42)
    p_pv = rng.uniform(0, 3000, n)
    p_wind = rng.uniform(0, 4000, n)
    soc = np.full(n, 0.5)
    
    pms = PowerManagementSystem()
    
    # 规则基调度
    p_ro, p_bess, p_curtail = pms.rule_based_dispatch(p_pv, p_wind, soc)
    metrics = pms.evaluate_performance(p_ro, p_pv + p_wind, p_bess, p_curtail)
    
    print("=== 规则基调度性能 ===")
    for k, v in metrics.items():
        print(f"  {k}: {v:.4f}")
