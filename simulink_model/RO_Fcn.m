function [Q_permeate, SEC, P_actual] = RO_Fcn(P_avail, T_feed, TDS_feed)
%RO_Fcn  反渗透海水淡化变负荷模型 (Simulink MATLAB Function)
%   输入: P_avail — 可用功率 (kW), T_feed — 进水温度 (°C), TDS_feed — 进水TDS (mg/L)
%   输出: Q_permeate — 产水流量 (m³/h), SEC — 比能耗 (kWh/m³), P_actual — 实际功率 (kW)

% 设计参数
Q_design    = 90;       % 设计产水量 (m³/h)
P_feed_des  = 65;       % 设计进水压力 (bar)
Q_feed_des  = 200;      % 设计进水流量 (m³/h)
Recovery    = 0.45;     % 设计回收率
A_perm      = 2.5;      % 纯水渗透系数 (L/(m²·h·bar))
A_total     = 120 * 37.2;  % 总膜面积 (m²)
eta_pump    = 0.85;     % 泵效率
eta_ERD     = 0.97;     % 能量回收效率
P_pretreat  = 150;      % 预处理功率 (kW)
P_design    = 1500;     % 设计总功率 (kW)

% 渗透压计算 (bar)
pi_osm = 0.0007 * TDS_feed * (T_feed + 273) / 273;

% 温度修正因子
TCF = exp(2640 * (1/298 - 1/(T_feed + 273)));

% 最低运行压力约束
P_min_pressure = 1.2 * pi_osm * 1.1;  % bar

if P_avail < P_pretreat * 0.8
    % 功率严重不足, 停机
    Q_permeate = 0;
    SEC = 0;
    P_actual = 0;
    return;
end

% 可用于高压泵的功率 (kW)
P_pump_avail = P_avail - P_pretreat;

% 计算设计工况下的泵功率
P_pump_design = Q_feed_des * P_feed_des / (eta_pump * 36);
P_erd_design = (Q_feed_des * (1 - Recovery)) * P_feed_des * 0.92 * eta_ERD / 36;
P_net_design = P_pump_design - P_erd_design;

% 功率比 (30%~100%)
power_ratio = max(0.3, min(1.0, P_pump_avail / P_net_design));

% 压力和流量按功率比调整
flow_ratio = power_ratio^0.6;
pressure_ratio = power_ratio^0.4;

Q_feed_act = Q_feed_des * flow_ratio;
P_feed_act = P_feed_des * pressure_ratio;

% 确保压力高于渗透压
P_feed_act = max(P_feed_act, P_min_pressure);

% 产水通量 (L/(m²·h))
J_w = A_perm * TCF * (P_feed_act - 1.1 * pi_osm);
J_w = max(J_w, 0);

% 产水流量 (m³/h)
Q_permeate = J_w * A_total / 1000;
Q_permeate = min(Q_permeate, Q_feed_act * Recovery * 1.2);
Q_permeate = max(Q_permeate, 0);

% 实际功率 (kW)
P_pump_act = Q_feed_act * P_feed_act / (eta_pump * 36);
Q_conc_act = Q_feed_act - Q_permeate;
P_erd_act = Q_conc_act * P_feed_act * 0.92 * eta_ERD / 36;
P_actual = P_pump_act - P_erd_act + P_pretreat;
P_actual = max(P_actual, 0);

% 比能耗 (kWh/m³)
if Q_permeate > 0.1
    SEC = P_actual / Q_permeate;
else
    SEC = 0;
end
end
