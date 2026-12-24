"""
典型气象数据生成模块
Typical Meteorological Data Generation Module

基于沿海地区（如渤海湾、海南等）典型气象数据，生成全年8760小时的
太阳辐照度、环境温度、风速等时间序列数据，用于新能源出力仿真。
"""

import numpy as np
from dataclasses import dataclass
from typing import Tuple


@dataclass
class WeatherData:
    """气象数据结构"""
    time_hours: np.ndarray       # 时间序列 (h), 0~8759
    irradiance: np.ndarray       # 太阳总辐照度 (W/m²)
    ambient_temp: np.ndarray     # 环境温度 (°C)
    wind_speed: np.ndarray       # 风速 (m/s)
    location: str                # 地点名称


def generate_coastal_weather(
    n_hours: int = 8760,
    location: str = "渤海湾沿海",
    seed: int = 42
) -> WeatherData:
    """
    生成沿海地区典型年气象数据
    
    Parameters
    ----------
    n_hours : int
        仿真小时数, 默认8760(一年)
    location : str
        地点名称
    seed : int
        随机种子, 保证可复现
    
    Returns
    -------
    WeatherData
        包含时间、辐照度、温度、风速的气象数据
    """
    rng = np.random.default_rng(seed)
    t = np.arange(n_hours)
    
    # ===== 太阳辐照度模型 =====
    # 基于正弦函数模拟日照周期, 加入季节变化
    day_of_year = (t // 24) % 365
    hour_of_day = t % 24
    
    # 日出日落时间随季节变化 (渤海湾纬度约39°N)
    sunrise = 6.0 - 1.5 * np.cos(2 * np.pi * (day_of_year - 172) / 365)
    sunset = 18.0 + 1.5 * np.cos(2 * np.pi * (day_of_year - 172) / 365)
    
    # 太阳高度角相关的辐照度
    solar_angle = np.pi * (hour_of_day - sunrise) / (sunset - sunrise)
    base_irradiance = np.where(
        (hour_of_day >= sunrise) & (hour_of_day <= sunset),
        1000 * np.sin(solar_angle) * np.clip(np.sin(solar_angle), 0, 1),
        0.0
    )
    
    # 季节性峰值辐照度变化 (夏季高、冬季低)
    seasonal_factor = 0.7 + 0.3 * np.cos(2 * np.pi * (day_of_year - 172) / 365)
    base_irradiance *= seasonal_factor
    
    # 云遮蔽随机扰动 (用自相关噪声模拟云层)
    cloud_noise = np.zeros(n_hours)
    cloud_noise[0] = 0.0
    for i in range(1, n_hours):
        cloud_noise[i] = 0.85 * cloud_noise[i-1] + rng.normal(0, 0.15)
    cloud_factor = np.clip(0.6 + 0.4 * cloud_noise, 0.1, 1.0)
    # 夜间不受云层影响
    cloud_factor = np.where(base_irradiance > 0, cloud_factor, 1.0)
    
    irradiance = np.clip(base_irradiance * cloud_factor, 0, 1200)
    
    # ===== 环境温度模型 =====
    # 年温度变化 (渤海湾: 冬季约-5°C, 夏季约30°C)
    annual_temp = 15.0 + 15.0 * np.cos(2 * np.pi * (day_of_year - 210) / 365)
    # 日温度变化 (昼夜温差约8°C)
    diurnal_temp = 4.0 * np.cos(2 * np.pi * (hour_of_day - 14) / 24)
    # 随机扰动
    temp_noise = rng.normal(0, 2.0, n_hours)
    # 平滑处理
    from scipy.ndimage import uniform_filter1d
    temp_noise = uniform_filter1d(temp_noise, size=6)
    
    ambient_temp = annual_temp + diurnal_temp + temp_noise
    
    # ===== 风速模型 =====
    # Weibull分布模拟风速, 沿海地区平均风速较高
    # 基础风速: 季节变化 (冬春季风大, 夏季风小)
    base_wind = 6.0 + 2.0 * np.cos(2 * np.pi * (day_of_year - 30) / 365)
    # 日变化 (白天风速略高)
    diurnal_wind = 1.0 * np.sin(2 * np.pi * (hour_of_day - 6) / 24)
    # 随机波动 (Weibull-like)
    wind_noise = rng.weibull(2.0, n_hours) * 3.0 - 1.5
    wind_noise = uniform_filter1d(wind_noise, size=4)
    
    wind_speed = np.clip(base_wind + diurnal_wind + wind_noise, 0.5, 25.0)
    
    return WeatherData(
        time_hours=t,
        irradiance=irradiance,
        ambient_temp=ambient_temp,
        wind_speed=wind_speed,
        location=location
    )


def generate_typical_day_weather(
    day_type: str = "summer_clear",
    n_points: int = 1440
) -> WeatherData:
    """
    生成典型日气象数据 (分钟级, 用于详细仿真)
    
    Parameters
    ----------
    day_type : str
        典型日类型: summer_clear, summer_cloudy, winter_clear, 
        transition_day, extreme_gusty
    n_points : int
        数据点数 (默认1440 = 24小时 * 60分钟)
    """
    rng = np.random.default_rng(42)
    t = np.linspace(0, 24, n_points, endpoint=False)
    t_hours = t
    
    configs = {
        "summer_clear": {"peak_irr": 950, "peak_temp": 32, "base_wind": 5, "cloud": 0.05},
        "summer_cloudy": {"peak_irr": 600, "peak_temp": 28, "base_wind": 7, "cloud": 0.4},
        "winter_clear": {"peak_irr": 550, "peak_temp": 5, "base_wind": 8, "cloud": 0.1},
        "transition_day": {"peak_irr": 750, "peak_temp": 20, "base_wind": 6, "cloud": 0.2},
        "extreme_gusty": {"peak_irr": 400, "peak_temp": 25, "base_wind": 12, "cloud": 0.5},
    }
    cfg = configs.get(day_type, configs["summer_clear"])
    
    # 辐照度
    sunrise_h, sunset_h = 5.5, 19.5
    solar_phase = np.pi * (t_hours - sunrise_h) / (sunset_h - sunrise_h)
    irr = np.where(
        (t_hours >= sunrise_h) & (t_hours <= sunset_h),
        cfg["peak_irr"] * np.sin(solar_phase) * np.clip(np.sin(solar_phase), 0, 1),
        0.0
    )
    # 云遮蔽
    cloud = rng.random(n_points)
    cloud_mask = np.where(cloud < cfg["cloud"], rng.uniform(0.2, 0.6, n_points), 1.0)
    cloud_mask = np.where(irr > 0, cloud_mask, 1.0)
    irradiance = np.clip(irr * cloud_mask, 0, 1200)
    
    # 温度
    ambient_temp = cfg["peak_temp"] - 6 + 6 * np.cos(2 * np.pi * (t_hours - 15) / 24)
    ambient_temp += rng.normal(0, 0.5, n_points)
    
    # 风速
    wind_speed = cfg["base_wind"] + 1.5 * np.sin(2 * np.pi * (t_hours - 6) / 24)
    if day_type == "extreme_gusty":
        wind_speed += rng.normal(0, 3.0, n_points)
    else:
        wind_speed += rng.normal(0, 1.0, n_points)
    wind_speed = np.clip(wind_speed, 0.5, 25.0)
    
    return WeatherData(
        time_hours=t_hours,
        irradiance=irradiance,
        ambient_temp=ambient_temp,
        wind_speed=wind_speed,
        location=f"典型日-{day_type}"
    )


if __name__ == "__main__":
    # 测试: 生成全年数据
    data = generate_coastal_weather()
    print(f"地点: {data.location}")
    print(f"数据点数: {len(data.time_hours)}")
    print(f"辐照度范围: {data.irradiance.min():.1f} ~ {data.irradiance.max():.1f} W/m²")
    print(f"温度范围: {data.ambient_temp.min():.1f} ~ {data.ambient_temp.max():.1f} °C")
    print(f"风速范围: {data.wind_speed.min():.1f} ~ {data.wind_speed.max():.1f} m/s")
