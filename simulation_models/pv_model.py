"""
光伏阵列仿真模型
Photovoltaic Array Simulation Model

基于单二极管等效电路模型, 考虑温度效应和辐照度修正,
模拟光伏阵列在不同工况下的出力特性。
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class PVParameters:
    """光伏阵列参数"""
    # 单块组件参数 (典型单晶硅组件)
    n_series: int = 20          # 串联组件数
    n_parallel: int = 50        # 并联支路数
    voc_stc: float = 41.0       # STC开路电压 (V)
    isc_stc: float = 10.5       # STC短路电流 (A)
    vmp_stc: float = 34.0       # STC最大功率点电压 (V)
    imp_stc: float = 9.8        # STC最大功率点电流 (A)
    p_stc: float = 333.0        # STC单组件额定功率 (W)
    
    # 温度系数
    temp_coeff_voc: float = -0.0028  # 电压温度系数 (%/°C -> /°C)
    temp_coeff_isc: float = 0.0004   # 电流温度系数 (%/°C -> /°C)
    temp_coeff_power: float = -0.0035  # 功率温度系数 (%/°C -> /°C)
    
    # 参考条件
    t_stc: float = 25.0         # STC温度 (°C)
    g_stc: float = 1000.0       # STC辐照度 (W/m²)
    noct: float = 45.0          # 额定工作温度 (°C)
    
    # 系统参数
    inverter_efficiency: float = 0.96  # 逆变器效率
    wiring_loss: float = 0.02         # 线路损耗
    mismatch_loss: float = 0.02       # 组件失配损耗
    soiling_loss: float = 0.03        # 污秽损耗 (沿海盐雾环境)
    
    @property
    def total_capacity_kw(self) -> float:
        """总装机容量 (kW)"""
        return self.n_series * self.n_parallel * self.p_stc / 1000.0


class PVArray:
    """
    光伏阵列模型
    
    基于单二极管模型简化公式, 计算给定辐照度和温度下的出力:
    P_pv = P_stc * (G/G_stc) * [1 + alpha_p * (T_cell - T_stc)] * eta_sys
    
    其中:
    - G: 实际辐照度
    - T_cell: 电池温度
    - alpha_p: 功率温度系数
    - eta_sys: 系统综合效率
    """
    
    def __init__(self, params: PVParameters = None):
        self.params = params or PVParameters()
    
    def cell_temperature(self, irradiance: np.ndarray, 
                         ambient_temp: np.ndarray,
                         wind_speed: np.ndarray) -> np.ndarray:
        """
        计算电池温度
        
        使用NOCT模型:
        T_cell = T_amb + (NOCT - 20) / 800 * G * (1 - 0.1 * v_wind)
        
        Parameters
        ----------
        irradiance : np.ndarray
            辐照度 (W/m²)
        ambient_temp : np.ndarray
            环境温度 (°C)
        wind_speed : np.ndarray
            风速 (m/s)
        
        Returns
        -------
        np.ndarray
            电池温度 (°C)
        """
        p = self.params
        wind_cooling = np.clip(1 - 0.1 * wind_speed, 0.5, 1.2)
        t_cell = ambient_temp + (p.noct - 20) / 800.0 * irradiance * wind_cooling
        return t_cell
    
    def dc_power(self, irradiance: np.ndarray, 
                 ambient_temp: np.ndarray,
                 wind_speed: np.ndarray) -> np.ndarray:
        """
        计算光伏阵列DC输出功率
        
        Parameters
        ----------
        irradiance : np.ndarray
            辐照度 (W/m²)
        ambient_temp : np.ndarray
            环境温度 (°C)
        wind_speed : np.ndarray
            风速 (m/s)
        
        Returns
        -------
        np.ndarray
            DC输出功率 (kW)
        """
        p = self.params
        
        # 电池温度
        t_cell = self.cell_temperature(irradiance, ambient_temp, wind_speed)
        
        # 辐照度修正因子
        g_ratio = irradiance / p.g_stc
        
        # 温度修正因子
        temp_factor = 1 + p.temp_coeff_power * (t_cell - p.t_stc)
        
        # 系统综合效率 (含逆变器、线路、失配、污秽)
        eta_sys = (p.inverter_efficiency * 
                   (1 - p.wiring_loss) * 
                   (1 - p.mismatch_loss) * 
                   (1 - p.soiling_loss))
        
        # DC功率 (kW)
        p_dc = p.total_capacity_kw * g_ratio * temp_factor * eta_sys
        
        # 非负约束 (夜间及低辐照时为0)
        p_dc = np.maximum(p_dc, 0.0)
        
        return p_dc
    
    def ac_power(self, irradiance: np.ndarray,
                 ambient_temp: np.ndarray,
                 wind_speed: np.ndarray) -> np.ndarray:
        """
        计算光伏阵列AC输出功率 (已含逆变器效率)
        注意: dc_power已包含逆变器效率, 此处直接返回
        """
        return self.dc_power(irradiance, ambient_temp, wind_speed)
    
    def capacity_factor(self, irradiance: np.ndarray,
                        ambient_temp: np.ndarray,
                        wind_speed: np.ndarray) -> float:
        """计算容量因子"""
        p_ac = self.ac_power(irradiance, ambient_temp, wind_speed)
        return np.mean(p_ac) / self.params.total_capacity_kw
    
    def annual_energy(self, irradiance: np.ndarray,
                      ambient_temp: np.ndarray,
                      wind_speed: np.ndarray) -> float:
        """计算年发电量 (kWh)"""
        p_ac = self.ac_power(irradiance, ambient_temp, wind_speed)
        return np.sum(p_ac)


if __name__ == "__main__":
    from weather_data import generate_coastal_weather
    
    weather = generate_coastal_weather()
    pv = PVArray()
    
    p_pv = pv.ac_power(weather.irradiance, weather.ambient_temp, weather.wind_speed)
    
    print(f"光伏装机容量: {pv.params.total_capacity_kw:.1f} kW")
    print(f"年发电量: {pv.annual_energy(weather.irradiance, weather.ambient_temp, weather.wind_speed)/1000:.1f} MWh")
    print(f"容量因子: {pv.capacity_factor(weather.irradiance, weather.ambient_temp, weather.wind_speed):.2%}")
    print(f"峰值功率: {p_pv.max():.1f} kW")
