"""
反渗透海水淡化系统模型
Reverse Osmosis Seawater Desalination System Model

基于Darcy定律和溶液扩散模型, 模拟反渗透膜组件的产水特性,
考虑进水温度、盐度、压力等对产水量和脱盐率的影响。
系统包含高压泵、能量回收装置(ERD)和膜组件。
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class ROSystemParameters:
    """反渗透海水淡化系统参数"""
    # 膜组件参数
    n_membranes: int = 120            # 膜元件数量
    membrane_area: float = 37.2       # 单支膜面积 (m²)
    water_permeability: float = 2.5   # 纯水渗透系数 (L/(m²·h·bar))
    salt_permeability: float = 0.015  # 盐渗透系数 (L/(m²·h))
    
    # 设计工况
    design_feed_pressure: float = 65.0    # 设计进水压力 (bar)
    design_recovery: float = 0.45         # 设计回收率
    design_feed_flow: float = 200.0       # 设计进水流量 (m³/h)
    design_permeate_flow: float = 90.0    # 设计产水流量 (m³/h)
    design_feed_tds: float = 35000.0      # 设计进水TDS (mg/L)
    design_temperature: float = 25.0      # 设计温度 (°C)
    
    # 高压泵参数
    pump_efficiency: float = 0.85         # 高压泵效率
    pump_rated_power: float = 1500.0      # 高压泵额定功率 (kW)
    
    # 能量回收装置参数
    erd_efficiency: float = 0.97          # 能量回收效率
    erd_enabled: bool = True              # 是否启用能量回收
    
    # 预处理系统功率
    pretreatment_power: float = 150.0     # 预处理系统功率 (kW)
    cip_power: float = 50.0               # CIP系统功率 (kW)
    
    # 产水水质
    design_salt_rejection: float = 0.998  # 设计脱盐率
    permeate_tds_limit: float = 500.0     # 产水TDS上限 (mg/L)
    
    @property
    def total_membrane_area(self) -> float:
        """总膜面积 (m²)"""
        return self.n_membranes * self.membrane_area


class RODesalination:
    """
    反渗透海水淡化系统模型
    
    核心方程:
    1. 产水通量: J_w = A * (ΔP - Δπ)
       - A: 纯水渗透系数
       - ΔP: 跨膜压差
       - ΔP: 渗透压差
    
    2. 渗透压: π = 0.0007 * TDS * (T + 273) / (273)
    
    3. 温度修正: A(T) = A(25) * exp(2640 * (1/298 - 1/(T+273)))
    
    4. 能耗: E = (Q_f * P_f - Q_c * P_c * ERD) / (eta_pump * Q_p)
    """
    
    def __init__(self, params: ROSystemParameters = None):
        self.params = params or ROSystemParameters()
        self.fouling_factor = 1.0     # 膜污染因子 (1=全新)
        self.operating_hours = 0.0    # 累计运行小时数
    
    def reset(self):
        """重置膜状态"""
        self.fouling_factor = 1.0
        self.operating_hours = 0.0
    
    def osmotic_pressure(self, tds: np.ndarray, temperature: np.ndarray) -> np.ndarray:
        """
        计算渗透压
        
        Parameters
        ----------
        tds : np.ndarray
            总溶解固体 (mg/L)
        temperature : np.ndarray
            温度 (°C)
        
        Returns
        -------
        np.ndarray
            渗透压 (bar)
        """
        return 0.0007 * tds * (temperature + 273) / 273
    
    def temperature_correction_factor(self, temperature: np.ndarray) -> np.ndarray:
        """
        温度修正因子
        
        使用Arrhenius型公式:
        TCF = exp(2640 * (1/298 - 1/(T+273)))
        """
        return np.exp(2640.0 * (1.0/298.0 - 1.0/(temperature + 273.0)))
    
    def permeate_flow(self, feed_pressure: np.ndarray,
                      feed_flow: np.ndarray,
                      feed_tds: np.ndarray,
                      temperature: np.ndarray) -> np.ndarray:
        """
        计算产水流量
        
        Parameters
        ----------
        feed_pressure : np.ndarray
            进水压力 (bar)
        feed_flow : np.ndarray
            进水流量 (m³/h)
        feed_tds : np.ndarray
            进水TDS (mg/L)
        temperature : np.ndarray
            进水温度 (°C)
        
        Returns
        -------
        np.ndarray
            产水流量 (m³/h)
        """
        p = self.params
        
        # 渗透压
        pi = self.osmotic_pressure(feed_tds, temperature)
        
        # 温度修正后的渗透系数
        tcf = self.temperature_correction_factor(temperature)
        A_corrected = p.water_permeability * tcf * self.fouling_factor
        
        # 有效跨膜压差 (考虑浓水侧压力损失约10%)
        effective_dp = feed_pressure - 1.1 * pi
        
        # 产水通量 (L/(m²·h))
        flux = A_corrected * np.maximum(effective_dp, 0)
        
        # 总产水流量 (m³/h)
        q_permeate = flux * p.total_membrane_area / 1000.0
        
        # 物理约束: 产水量不超过进水量
        q_permeate = np.minimum(q_permeate, feed_flow * p.design_recovery * 1.2)
        q_permeate = np.maximum(q_permeate, 0.0)
        
        return q_permeate
    
    def permeate_tds(self, feed_tds: np.ndarray,
                     feed_pressure: np.ndarray,
                     temperature: np.ndarray) -> np.ndarray:
        """
        计算产水TDS
        
        使用简化的溶液-扩散模型
        """
        p = self.params
        pi = self.osmotic_pressure(feed_tds, temperature)
        tcf = self.temperature_correction_factor(temperature)
        
        # 盐通量与浓度差成正比
        rejection = p.design_salt_rejection * tcf * self.fouling_factor
        rejection = np.clip(rejection, 0.95, 0.9999)
        
        permeate_tds = feed_tds * (1 - rejection)
        return permeate_tds
    
    def specific_energy_consumption(
        self,
        feed_pressure: np.ndarray,
        feed_flow: np.ndarray,
        permeate_flow: np.ndarray,
        temperature: np.ndarray,
        feed_tds: np.ndarray
    ) -> np.ndarray:
        """
        计算比能耗 (kWh/m³)
        
        SEC = (Q_f * P_f - Q_c * P_c * eta_ERD) / (eta_pump * Q_p * 36)
        
        其中:
        - Q_f: 进水流量
        - P_f: 进水压力
        - Q_c: 浓水流量
        - P_c: 浓水压力
        - eta_ERD: 能量回收效率
        - eta_pump: 泵效率
        - Q_p: 产水流量
        - 36: 单位换算系数 (bar·m³/h -> kW)
        """
        p = self.params
        
        # 浓水流量和压力
        q_concentrate = feed_flow - permeate_flow
        p_concentrate = feed_pressure * 0.92  # 浓水侧压力损失约8%
        
        # 高压泵功率 (kW)
        pump_power = feed_flow * feed_pressure / (p.pump_efficiency * 36)
        
        # 能量回收功率 (kW)
        if p.erd_enabled:
            erd_power = (q_concentrate * p_concentrate * p.erd_efficiency) / 36
        else:
            erd_power = 0.0
        
        # 净功耗 (kW)
        net_power = pump_power - erd_power + p.pretreatment_power
        
        # 比能耗 (kWh/m³)
        safe_permeate = np.maximum(permeate_flow, 1.0)
        sec = net_power / safe_permeate
        
        return sec
    
    def system_power(self, feed_pressure: np.ndarray,
                     feed_flow: np.ndarray,
                     permeate_flow: np.ndarray,
                     temperature: np.ndarray,
                     feed_tds: np.ndarray) -> np.ndarray:
        """
        计算系统总功率 (kW)
        """
        p = self.params
        
        q_concentrate = feed_flow - permeate_flow
        p_concentrate = feed_pressure * 0.92
        
        pump_power = feed_flow * feed_pressure / (p.pump_efficiency * 36)
        
        if p.erd_enabled:
            erd_power = (q_concentrate * p_concentrate * p.erd_efficiency) / 36
        else:
            erd_power = 0.0
        
        total_power = pump_power - erd_power + p.pretreatment_power
        return np.maximum(total_power, p.pretreatment_power)
    
    def simulate_constant_load(self, n_hours: int,
                                temperature: np.ndarray,
                                feed_tds: np.ndarray = None) -> dict:
        """
        模拟恒定负荷运行 (设计工况)
        
        Returns
        -------
        dict
            包含产水量、能耗、水质等时间序列
        """
        p = self.params
        if feed_tds is None:
            feed_tds = np.full(n_hours, p.design_feed_tds)
        
        feed_pressure = np.full(n_hours, p.design_feed_pressure)
        feed_flow = np.full(n_hours, p.design_feed_flow)
        
        # 温度对产水的影响
        permeate = self.permeate_flow(feed_pressure, feed_flow, feed_tds, temperature)
        perm_tds = self.permeate_tds(feed_tds, feed_pressure, temperature)
        sec = self.specific_energy_consumption(
            feed_pressure, feed_flow, permeate, temperature, feed_tds
        )
        power = self.system_power(feed_pressure, feed_flow, permeate, temperature, feed_tds)
        
        # 膜污染累积 (简化: 每1000小时增加1%污染)
        fouling = 1.0 - 0.001 * np.arange(n_hours) / 1000
        self.fouling_factor = max(fouling[-1], 0.75)
        
        return {
            'permeate_flow': permeate,
            'permeate_tds': perm_tds,
            'sec': sec,
            'power': power,
            'feed_pressure': feed_pressure,
            'recovery': permeate / feed_flow,
            'fouling_factor': fouling
        }
    
    def simulate_variable_load(self, power_available: np.ndarray,
                                temperature: np.ndarray,
                                feed_tds: np.ndarray = None) -> dict:
        """
        模拟变负荷运行 (可再生能源供电)
        
        根据可用功率调整进水压力和流量, 实现功率跟踪运行。
        
        Parameters
        ----------
        power_available : np.ndarray
            可用功率序列 (kW)
        temperature : np.ndarray
            温度序列 (°C)
        feed_tds : np.ndarray or None
            进水TDS序列
        
        Returns
        -------
        dict
            运行参数时间序列
        """
        p = self.params
        n = len(power_available)
        
        if feed_tds is None:
            feed_tds = np.full(n, p.design_feed_tds)
        
        permeate = np.zeros(n)
        perm_tds = np.zeros(n)
        sec = np.zeros(n)
        actual_power = np.zeros(n)
        feed_pressure = np.zeros(n)
        feed_flow = np.zeros(n)
        
        for i in range(n):
            p_avail = power_available[i]
            
            # 最小功率保障 (预处理系统)
            if p_avail < p.pretreatment_power * 0.8:
                # 功率不足, 系统停机
                permeate[i] = 0
                perm_tds[i] = 0
                sec[i] = 0
                actual_power[i] = 0
                feed_pressure[i] = 0
                feed_flow[i] = 0
                continue
            
            # 可用于高压泵的功率
            pump_power_avail = p_avail - p.pretreatment_power
            
            # 根据可用功率计算运行工况
            # 功率比 = 可用功率 / 设计功率
            design_pump_power = (p.design_feed_flow * p.design_feed_pressure / 
                                (p.pump_efficiency * 36))
            if p.erd_enabled:
                design_pump_power -= ((p.design_feed_flow * (1 - p.design_recovery)) * 
                                     p.design_feed_pressure * 0.92 * p.erd_efficiency / 36)
            
            power_ratio = np.clip(pump_power_avail / max(design_pump_power, 1), 0.3, 1.0)
            
            # 压力和流量按功率比调整 (P ∝ Q² 近似)
            flow_ratio = power_ratio ** 0.6  # 流量与功率的非线性关系
            pressure_ratio = power_ratio ** 0.4
            
            feed_flow[i] = p.design_feed_flow * flow_ratio
            feed_pressure[i] = p.design_feed_pressure * pressure_ratio
            
            # 限制最低运行压力 (必须超过渗透压)
            pi = self.osmotic_pressure(feed_tds[i], temperature[i])
            min_pressure = 1.2 * pi
            feed_pressure[i] = max(feed_pressure[i], min_pressure)
            
            # 计算产水
            q_p = self.permeate_flow(
                np.array([feed_pressure[i]]),
                np.array([feed_flow[i]]),
                np.array([feed_tds[i]]),
                np.array([temperature[i]])
            )[0]
            permeate[i] = q_p
            
            tds_p = self.permeate_tds(
                np.array([feed_tds[i]]),
                np.array([feed_pressure[i]]),
                np.array([temperature[i]])
            )[0]
            perm_tds[i] = tds_p
            
            # 实际功耗
            actual_power[i] = self.system_power(
                np.array([feed_pressure[i]]),
                np.array([feed_flow[i]]),
                np.array([q_p]),
                np.array([temperature[i]]),
                np.array([feed_tds[i]])
            )[0]
            
            # 比能耗
            if q_p > 0:
                sec[i] = actual_power[i] / q_p
            else:
                sec[i] = 0
        
        return {
            'permeate_flow': permeate,
            'permeate_tds': perm_tds,
            'sec': sec,
            'power': actual_power,
            'feed_pressure': feed_pressure,
            'feed_flow': feed_flow,
            'recovery': np.where(feed_flow > 0, permeate / feed_flow, 0)
        }


if __name__ == "__main__":
    ro = RODesalination()
    print(f"膜组件数量: {ro.params.n_membranes}")
    print(f"设计产水量: {ro.params.design_permeate_flow} m³/h")
    print(f"设计比能耗: ~{ro.params.design_feed_pressure * ro.params.design_feed_flow / (ro.params.pump_efficiency * 36 * ro.params.design_permeate_flow):.2f} kWh/m³")
    
    # 测试恒定负荷
    temp = np.full(24, 25.0)
    result = ro.simulate_constant_load(24, temp)
    print(f"平均产水量: {np.mean(result['permeate_flow']):.1f} m³/h")
    print(f"平均比能耗: {np.mean(result['sec']):.2f} kWh/m³")
