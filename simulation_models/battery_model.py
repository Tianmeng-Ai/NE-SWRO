"""
储能系统仿真模型
Battery Energy Storage System (BESS) Simulation Model

采用等效电路模型模拟锂离子电池储能系统的充放电行为,
考虑SOC约束、充放电效率、功率限制和循环寿命衰减。
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class BatteryParameters:
    """储能系统参数"""
    # 基本参数
    nominal_capacity_kwh: float = 5000.0   # 额定容量 (kWh)
    rated_power_kw: float = 2000.0          # 额定充放电功率 (kW)
    nominal_voltage: float = 750.0          # 额定电压 (V)
    
    # SOC约束
    soc_min: float = 0.10                   # 最低SOC
    soc_max: float = 0.90                   # 最高SOC
    soc_init: float = 0.50                  # 初始SOC
    
    # 效率参数
    charge_efficiency: float = 0.95         # 充电效率
    discharge_efficiency: float = 0.95      # 放电效率
    self_discharge_rate: float = 0.0001     # 自放电率 (每小时)
    
    # 功率约束
    max_charge_rate: float = 1.0            # 最大充电倍率 (C-rate)
    max_discharge_rate: float = 1.0         # 最大放电倍率 (C-rate)
    
    # 寿命参数
    cycle_life: float = 6000.0              # 循环寿命 (80% DoD)
    calendar_life_years: float = 15.0       # 日历寿命 (年)
    
    # 成本参数
    cost_per_kwh: float = 1200.0            # 单位容量成本 (元/kWh)
    cost_per_kw: float = 500.0              # 单位功率成本 (元/kW)


class BatteryStorage:
    """
    储能系统模型
    
    状态方程:
    SOC(t+1) = SOC(t) + (P_charge * eta_charge - P_discharge / eta_discharge) 
               * dt / E_nominal - self_discharge * dt
    
    功率约束:
    - 充电功率 <= min(P_rated, C_max * E_nominal * (SOC_max - SOC))
    - 放电功率 <= min(P_rated, C_max * E_nominal * (SOC - SOC_min))
    """
    
    def __init__(self, params: BatteryParameters = None):
        self.params = params or BatteryParameters()
        self.soc = self.params.soc_init
        self.total_throughput = 0.0      # 累计吞吐电量 (kWh)
        self.cycle_count = 0.0           # 等效循环次数
        self.degradation_factor = 1.0    # 容量衰减因子
    
    def reset(self, soc_init: float = None):
        """重置储能状态"""
        self.soc = soc_init or self.params.soc_init
        self.total_throughput = 0.0
        self.cycle_count = 0.0
        self.degradation_factor = 1.0
    
    @property
    def available_capacity(self) -> float:
        """当前可用容量 (考虑衰减)"""
        return self.params.nominal_capacity_kwh * self.degradation_factor
    
    @property
    def current_energy(self) -> float:
        """当前储能量 (kWh)"""
        return self.soc * self.available_capacity
    
    def max_charge_power(self) -> float:
        """
        计算当前状态下最大允许充电功率 (kW)
        
        Returns
        -------
        float
            最大充电功率
        """
        p = self.params
        headroom = (p.soc_max - self.soc) * self.available_capacity
        power_limit = min(
            p.rated_power_kw,
            p.max_charge_rate * self.available_capacity,
            headroom / 1.0  # 假设dt=1h
        )
        return max(power_limit, 0.0)
    
    def max_discharge_power(self) -> float:
        """
        计算当前状态下最大允许放电功率 (kW)
        
        Returns
        -------
        float
            最大放电功率
        """
        p = self.params
        available = (self.soc - p.soc_min) * self.available_capacity
        power_limit = min(
            p.rated_power_kw,
            p.max_discharge_rate * self.available_capacity,
            available / 1.0  # 假设dt=1h
        )
        return max(power_limit, 0.0)
    
    def step(self, power_kw: float, dt: float = 1.0) -> dict:
        """
        执行一个时间步的储能操作
        
        Parameters
        ----------
        power_kw : float
            功率指令 (kW), 正=充电, 负=放电
        dt : float
            时间步长 (h)
        
        Returns
        -------
        dict
            {
                'actual_power': 实际执行功率 (kW),
                'soc': 更新后SOC,
                'energy_stored': 当前储能量 (kWh),
                'power_limited': 是否功率受限 (bool)
            }
        """
        p = self.params
        power_limited = False
        
        # 功率限幅
        if power_kw > 0:  # 充电
            max_p = self.max_charge_power()
            actual_power = min(power_kw, max_p)
            if actual_power < power_kw:
                power_limited = True
            
            # 充电能量 (考虑效率)
            energy_in = actual_power * dt * p.charge_efficiency
            self.soc += energy_in / self.available_capacity
            
        elif power_kw < 0:  # 放电
            max_p = self.max_discharge_power()
            actual_power = max(power_kw, -max_p)
            if actual_power > power_kw:
                power_limited = True
            
            # 放电能量 (考虑效率)
            energy_out = abs(actual_power) * dt / p.discharge_efficiency
            self.soc -= energy_out / self.available_capacity
            
        else:
            actual_power = 0.0
        
        # SOC限幅
        self.soc = np.clip(self.soc, p.soc_min, p.soc_max)
        
        # 自放电
        self.soc -= p.self_discharge_rate * dt
        self.soc = max(self.soc, p.soc_min)
        
        # 累计吞吐量和循环计数
        self.total_throughput += abs(actual_power) * dt
        self.cycle_count = self.total_throughput / (2 * self.available_capacity)
        
        # 容量衰减模型 (简化: 基于等效循环次数)
        if self.cycle_count > 0:
            self.degradation_factor = max(
                0.80,  # 最低保持80%容量
                1.0 - 0.00002 * self.cycle_count  # 线性衰减模型
            )
        
        return {
            'actual_power': actual_power,
            'soc': self.soc,
            'energy_stored': self.current_energy,
            'power_limited': power_limited
        }
    
    def simulate_series(self, power_commands: np.ndarray, 
                        dt: float = 1.0) -> dict:
        """
        批量模拟储能系统运行
        
        Parameters
        ----------
        power_commands : np.ndarray
            功率指令序列 (kW), 正=充电, 负=放电
        dt : float
            时间步长 (h)
        
        Returns
        -------
        dict
            包含SOC序列、实际功率序列等
        """
        self.reset()
        n = len(power_commands)
        
        soc_history = np.zeros(n)
        power_actual = np.zeros(n)
        energy_stored = np.zeros(n)
        
        for i in range(n):
            result = self.step(power_commands[i], dt)
            soc_history[i] = result['soc']
            power_actual[i] = result['actual_power']
            energy_stored[i] = result['energy_stored']
        
        return {
            'soc': soc_history,
            'power_actual': power_actual,
            'energy_stored': energy_stored,
            'total_throughput': self.total_throughput,
            'cycle_count': self.cycle_count,
            'degradation': self.degradation_factor
        }


if __name__ == "__main__":
    bat = BatteryStorage()
    print(f"储能额定容量: {bat.params.nominal_capacity_kwh} kWh")
    print(f"储能额定功率: {bat.params.rated_power_kw} kW")
    print(f"初始SOC: {bat.soc}")
    
    # 测试充放电
    commands = np.array([1000, 1000, 1000, -500, -500, -1000, 0, 0, 500, -800])
    result = bat.simulate_series(commands)
    print(f"最终SOC: {result['soc'][-1]:.3f}")
    print(f"等效循环次数: {result['cycle_count']:.2f}")
