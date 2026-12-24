%% init_params.m — 新能源耦合海水淡化系统参数初始化
%  运行此脚本初始化所有仿真参数到 MATLAB 工作区
%  适用于 Simulink 模型: new_energy_seawater_desalination.slx

clear; clc;
fprintf('=== 初始化新能源耦合海水淡化系统参数 ===\n\n');

%% ===================== 仿真参数 =====================
sim_cfg.Ts        = 1;          % 仿真步长 (s), 1秒
sim_cfg.T_total   = 86400;      % 总仿真时长 (s), 24小时
sim_cfg.N         = sim_cfg.T_total / sim_cfg.Ts;  % 总步数

%% ===================== 时间序列 =====================
t = (0:sim_cfg.Ts:sim_cfg.T_total-sim_cfg.Ts)';   % 列向量
time_hours = t / 3600;                  % 转换为小时

%% ===================== 气象数据生成 =====================
% 夏季晴天典型日 (24小时, 1秒分辨率)
location = '渤海湾沿海';

% 太阳辐照度 (W/m²)
sunrise_h = 5.5;  sunset_h = 19.5;
solar_phase = pi * (time_hours - sunrise_h) / (sunset_h - sunrise_h);
irradiance = zeros(size(time_hours));
day_mask = (time_hours >= sunrise_h) & (time_hours <= sunset_h);
irradiance(day_mask) = 950 * sin(solar_phase(day_mask)) .* max(sin(solar_phase(day_mask)), 0);
% 加入轻微云遮蔽扰动
rng(42);
cloud = ones(size(irradiance));
cloud_idx = rand(size(irradiance)) < 0.05;
cloud(cloud_idx) = 0.3 + 0.4 * rand(sum(cloud_idx), 1);
cloud(~day_mask) = 1;
irradiance = max(irradiance .* cloud, 0);

% 环境温度 (°C)
ambient_temp = 26 + 6 * cos(2*pi*(time_hours - 15)/24) + 0.5*randn(size(time_hours));

% 风速 (m/s)
wind_speed = 5 + 1.5*sin(2*pi*(time_hours - 6)/24) + 1.0*randn(size(time_hours));
wind_speed = max(wind_speed, 0.5);

% 进水温度 (近似等于环境温度)
feed_temp = ambient_temp;

% 进水TDS (mg/L)
feed_tds = 35000 * ones(size(time_hours));

%% ===================== 光伏阵列参数 =====================
PV.n_series    = 20;        % 串联组件数
PV.n_parallel  = 80;        % 并联支路数
PV.P_stc       = 333;       % STC单组件功率 (W)
PV.Voc_stc     = 41.0;      % STC开路电压 (V)
PV.Isc_stc     = 10.5;      % STC短路电流 (A)
PV.temp_coeff  = -0.0035;   % 功率温度系数 (1/°C)
PV.NOCT        = 45;        % 额定工作温度 (°C)
PV.G_stc       = 1000;      % STC辐照度 (W/m²)
PV.T_stc       = 25;        % STC温度 (°C)
PV.eta_inv     = 0.96;      % 逆变器效率
PV.eta_sys     = 0.96 * 0.98 * 0.98 * 0.97;  % 系统综合效率
PV.P_rated     = PV.n_series * PV.n_parallel * PV.P_stc / 1000;  % 额定功率 (kW)
fprintf('光伏装机容量: %.0f kW\n', PV.P_rated);

%% ===================== 风力发电参数 =====================
WT.P_rated     = 2000;      % 单机额定功率 (kW)
WT.n_turbines  = 3;         % 风机台数
WT.v_in        = 3;         % 切入风速 (m/s)
WT.v_rated     = 12;        % 额定风速 (m/s)
WT.v_out       = 25;        % 切出风速 (m/s)
WT.hub_height  = 80;        % 轮毂高度 (m)
WT.ref_height  = 10;        % 参考测风高度 (m)
WT.alpha_shear = 0.14;      % 风切变指数
WT.rho         = 1.225;     % 空气密度 (kg/m³)
WT.eta_gear    = 0.97;      % 齿轮箱效率
WT.eta_gen     = 0.96;      % 发电机效率
WT.eta_conv    = 0.95;      % 变流器效率
WT.P_total_rated = WT.P_rated * WT.n_turbines;  % 总额定功率 (kW)
fprintf('风电装机容量: %.0f kW\n', WT.P_total_rated);

%% ===================== 储能系统参数 =====================
BESS.E_rated   = 5000;      % 额定容量 (kWh)
BESS.P_rated   = 2000;      % 额定充放电功率 (kW)
BESS.SOC_min   = 0.10;      % 最低SOC
BESS.SOC_max   = 0.90;      % 最高SOC
BESS.SOC_init  = 0.50;      % 初始SOC
BESS.eta_ch    = 0.95;      % 充电效率
BESS.eta_dis   = 0.95;      % 放电效率
BESS.C_max     = 1.0;       % 最大倍率 (C-rate)
BESS.V_nom     = 750;       % 额定电压 (V)
fprintf('储能容量: %.0f kWh, 功率: %.0f kW\n', BESS.E_rated, BESS.P_rated);

%% ===================== 反渗透海水淡化参数 =====================
RO.Q_design    = 90;        % 设计产水量 (m³/h)
RO.P_feed_design = 65;      % 设计进水压力 (bar)
RO.Q_feed_design = 200;     % 设计进水流量 (m³/h)
RO.Recovery    = 0.45;      % 设计回收率
RO.TDS_design  = 35000;     % 设计进水TDS (mg/L)
RO.T_design    = 25;        % 设计温度 (°C)
RO.A_perm      = 2.5;       % 纯水渗透系数 (L/(m²·h·bar))
RO.n_membranes = 120;       % 膜元件数
RO.A_membrane  = 37.2;      % 单支膜面积 (m²)
RO.A_total     = RO.n_membranes * RO.A_membrane;  % 总膜面积 (m²)
RO.eta_pump    = 0.85;      % 高压泵效率
RO.P_pump_rated = 1500;     % 高压泵额定功率 (kW)
RO.eta_ERD     = 0.97;      % 能量回收效率
RO.P_pretreat  = 150;       % 预处理功率 (kW)
RO.rejection   = 0.998;     % 设计脱盐率
RO.fouling     = 1.0;       % 膜污染因子

% 计算设计比能耗
RO.sec_design = (RO.Q_feed_design * RO.P_feed_design / (RO.eta_pump * 36) - ...
    (RO.Q_feed_design * (1-RO.Recovery)) * RO.P_feed_design * 0.92 * RO.eta_ERD / 36 + ...
    RO.P_pretreat) / RO.Q_design;
fprintf('海淡设计产水: %.0f m³/h, 比能耗: %.2f kWh/m³\n', RO.Q_design, RO.sec_design);

%% ===================== 功率管理参数 =====================
PMS.P_ro_design = 1500;     % 海淡设计总功率 (kW)
PMS.P_ro_min    = 300;      % 海淡最低运行功率 (kW)
PMS.P_ro_max    = 1800;     % 海淡最大功率 (kW)
PMS.smooth_window = 6;      % 平滑窗口 (h) → 用于移动平均
PMS.fluct_threshold = 0.15; % 波动阈值
PMS.SOC_target  = 0.50;     % 目标SOC
PMS.w_energy    = 0.4;      % 能耗权重
PMS.w_stability = 0.4;      % 稳定性权重
PMS.w_utiliz    = 0.2;      % 利用率权重

%% ===================== 生成风速（轮毂高度修正） =====================
wind_speed_hub = wind_speed * (WT.hub_height / WT.ref_height)^WT.alpha_shear;

%% ===================== 预计算新能源出力 =====================
% 光伏出力 (kW)
cell_temp = ambient_temp + (PV.NOCT - 20) / 800 * irradiance .* (1 - 0.1*wind_speed);
g_ratio = irradiance / PV.G_stc;
temp_factor = 1 + PV.temp_coeff * (cell_temp - PV.T_stc);
P_pv = PV.P_rated * g_ratio .* temp_factor * PV.eta_sys;
P_pv = max(P_pv, 0);

% 风电出力 (kW) — 单机
P_wt_single = zeros(size(wind_speed_hub));
for i = 1:length(wind_speed_hub)
    v = wind_speed_hub(i);
    if v < WT.v_in
        P_wt_single(i) = 0;
    elseif v < WT.v_rated
        P_wt_single(i) = WT.P_rated * (v^3 - WT.v_in^3) / (WT.v_rated^3 - WT.v_in^3);
    elseif v <= WT.v_out
        P_wt_single(i) = WT.P_rated;
    else
        P_wt_single(i) = 0;
    end
end
P_wt_single = P_wt_single * WT.eta_gear * WT.eta_gen * WT.eta_conv;
P_wind = P_wt_single * WT.n_turbines;

% 新能源总出力
P_re = P_pv + P_wind;

%% ===================== 创建 Simulink 输入数据对象 =====================
% 使用 timeseries 构造 Simulink From Workspace 所需信号
ts_irradiance   = timeseries(irradiance, t);
ts_ambient_temp = timeseries(ambient_temp, t);
ts_wind_hub     = timeseries(wind_speed_hub, t);
ts_feed_temp    = timeseries(feed_temp, t);
ts_feed_tds     = timeseries(feed_tds, t);
ts_P_pv         = timeseries(P_pv, t);
ts_P_wind       = timeseries(P_wind, t);
ts_P_re         = timeseries(P_re, t);

fprintf('\n=== 参数初始化完成, 共 %d 个数据点 (%.0f h) ===\n', sim_cfg.N, sim_cfg.T_total/3600);
fprintf('新能源总装机: %.0f kW\n', PV.P_rated + WT.P_total_rated);
fprintf('新能源日均出力: %.0f kW\n', mean(P_re));
fprintf('新能源峰值出力: %.0f kW\n', max(P_re));
