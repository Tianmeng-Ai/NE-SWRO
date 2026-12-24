"""
风力发电仿真模型
Wind Turbine Simulation Model

基于风力机功率特性曲线, 采用分段功率模型模拟风力发电机组出力。
考虑切入风速、额定风速、切出风速等关键参数。
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class WindTurbineParameters:
    """风力发电机组参数 (典型5MW海上风机缩比)"""
    rated_power: float = 2000.0    # 额定功率 (kW)
    n_turbines: int = 3            # 风机台数
    rotor_diameter: float = 90.0   # 风轮直径 (m)
    hub_height: float = 80.0       # 轮毂高度 (m)
    
    # 风速参数
    cut_in_speed: float = 3.0      # 切入风速 (m/s)
    rated_speed: float = 12.0      # 额定风速 (m/s)
    cut_out_speed: float = 25.0    # 切出风速 (m/s)
    
    # 功率曲线参数
    air_density: float = 1.225     # 空气密度 (kg/m³)
    cp_max: float = 0.45           # 最大风能利用系数
    
    # 效率参数
    gearbox_eff: float = 0.97      # 齿轮箱效率
    generator_eff: float = 0.96    # 发电机效率
    converter_eff: float = 0.95    # 变流器效率
    
    @property
    def total_capacity_kw(self) -> float:
        """总装机容量 (kW)"""
        return self.rated_power * self.n_turbines


class WindTurbine:
    """
    风力发电机组模型
    
    功率曲线模型:
    - v < v_cut_in: P = 0
    - v_cut_in <= v < v_rated: P = P_rated * (v³ - v_ci³) / (v_r³ - v_ci³)
    - v_rated <= v <= v_cut_out: P = P_rated
    - v > v_cut_out: P = 0
    
    考虑空气密度修正和机械效率。
    """
    
    def __init__(self, params: WindTurbineParameters = None):
        self.params = params or WindTurbineParameters()
    
    def single_turbine_power(self, wind_speed: np.ndarray,
                              air_density: float = None) -> np.ndarray:
        """
        计算单台风机输出功率
        
        Parameters
        ----------
        wind_speed : np.ndarray
            轮毂高度处风速 (m/s)
        air_density : float or None
            空气密度 (kg/m³), None则使用默认值
        
        Returns
        -------
        np.ndarray
            单机输出功率 (kW)
        """
        p = self.params
        rho = air_density or p.air_density
        
        v = np.asarray(wind_speed, dtype=float)
        power = np.zeros_like(v)
        
        # 区间1: 切入风速以下 (停机)
        mask_off = v < p.cut_in_speed
        
        # 区间2: 切入~额定 (部分负荷)
        mask_partial = (v >= p.cut_in_speed) & (v < p.rated_speed)
        if np.any(mask_partial):
            v_p = v[mask_partial]
            power[mask_partial] = p.rated_power * (
                (v_p**3 - p.cut_in_speed**3) / 
                (p.rated_speed**3 - p.cut_in_speed**3)
            )
        
        # 区间3: 额定~切出 (满负荷)
        mask_rated = (v >= p.rated_speed) & (v <= p.cut_out_speed)
        power[mask_rated] = p.rated_power
        
        # 区间4: 切出以上 (保护停机)
        mask_cutout = v > p.cut_out_speed
        power[mask_cutout] = 0.0
        
        # 空气密度修正 (相对于标准密度)
        density_correction = rho / 1.225
        power *= density_correction
        
        # 机械电气效率
        eta_total = p.gearbox_eff * p.generator_eff * p.converter_eff
        power *= eta_total
        
        return power
    
    def total_power(self, wind_speed: np.ndarray,
                    air_density: float = None) -> np.ndarray:
        """
        计算风电场总输出功率
        
        Parameters
        ----------
        wind_speed : np.ndarray
            风速 (m/s)
        air_density : float or None
            空气密度
        
        Returns
        -------
        np.ndarray
            风电场总功率 (kW)
        """
        p_single = self.single_turbine_power(wind_speed, air_density)
        return p_single * self.params.n_turbines
    
    def wind_shear_correction(self, wind_speed_ref: np.ndarray,
                               height_ref: float = 10.0,
                               height_hub: float = None) -> np.ndarray:
        """
        风切变修正: 将参考高度风速转换为轮毂高度风速
        
        使用幂律: v_hub = v_ref * (h_hub / h_ref)^alpha
        沿海地区alpha约0.14
        
        Parameters
        ----------
        wind_speed_ref : np.ndarray
            参考高度风速 (m/s)
        height_ref : float
            参考高度 (m)
        height_hub : float or None
            轮毂高度 (m)
        
        Returns
        -------
        np.ndarray
            轮毂高度风速 (m/s)
        """
        h_hub = height_hub or self.params.hub_height
        alpha = 0.14  # 沿海风切变指数
        return wind_speed_ref * (h_hub / height_ref) ** alpha
    
    def capacity_factor(self, wind_speed: np.ndarray) -> float:
        """计算容量因子"""
        p_total = self.total_power(wind_speed)
        return np.mean(p_total) / self.params.total_capacity_kw
    
    def annual_energy(self, wind_speed: np.ndarray) -> float:
        """计算年发电量 (kWh)"""
        return np.sum(self.total_power(wind_speed))
    
    def power_curve(self, v_range: tuple = (0, 30), n_points: int = 301) -> tuple:
        """
        生成功率特性曲线
        
        Returns
        -------
        tuple
            (风速数组, 单机功率数组)
        """
        v = np.linspace(v_range[0], v_range[1], n_points)
        p = self.single_turbine_power(v)
        return v, p


if __name__ == "__main__":
    from weather_data import generate_coastal_weather
    
    weather = generate_coastal_weather()
    wt = WindTurbine()
    
    # 风切变修正到轮毂高度
    v_hub = wt.wind_shear_correction(weather.wind_speed)
    p_wt = wt.total_power(v_hub)
    
    print(f"风电场装机容量: {wt.params.total_capacity_kw:.1f} kW")
    print(f"年发电量: {wt.annual_energy(v_hub)/1000:.1f} MWh")
    print(f"容量因子: {wt.capacity_factor(v_hub):.2%}")
    print(f"峰值功率: {p_wt.max():.1f} kW")
