function [Q_permeate, SEC, P_ro] = ro_simfcn(P_avail, T_feed, TDS_feed)
%#codegen
% ro_simfcn — 反渗透海水淡化变负荷模型
%   P_avail:    可用功率 (kW)
%   T_feed:     进水温度 (°C)
%   TDS_feed:   进水TDS (mg/L)
%   Q_permeate: 产水流量 (m³/h)
%   SEC:        比能耗 (kWh/m³)
%   P_ro:       系统实际功率 (kW)

Q_des     = 90;
Pf_des    = 65;
Qf_des    = 200;
Recov     = 0.45;
A_perm    = 2.5;
A_total   = 120 * 37.2;
eta_pump  = 0.85;
eta_ERD   = 0.97;
P_pret    = 150;

% 渗透压
pi_osm = 0.0007 * TDS_feed * (T_feed + 273) / 273;

% 温度修正
TCF = exp(2640 * (1/298 - 1/(T_feed + 273)));

% 最低压力约束
P_min_bar = 1.2 * pi_osm * 1.1;

if P_avail < P_pret * 0.8
    Q_permeate = 0;  SEC = 0;  P_ro = 0;
    return;
end

% 可用泵功率
P_pump_avail = P_avail - P_pret;

% 设计泵功率 (净)
P_pump_des = Qf_des * Pf_des / (eta_pump * 36);
P_erd_des  = Qf_des * (1 - Recov) * Pf_des * 0.92 * eta_ERD / 36;
P_net_des  = P_pump_des - P_erd_des;

% 功率比
power_ratio = max(0.3, min(1.0, P_pump_avail / P_net_des));

% 流量压力调整
flow_ratio     = power_ratio^0.6;
pressure_ratio = power_ratio^0.4;

Qf_act = Qf_des * flow_ratio;
Pf_act = Pf_des * pressure_ratio;
Pf_act = max(Pf_act, P_min_bar);

% 产水通量
Jw = A_perm * TCF * max(Pf_act - 1.1 * pi_osm, 0);
Q_permeate = Jw * A_total / 1000;
Q_permeate = min(Q_permeate, Qf_act * Recov * 1.2);
Q_permeate = max(Q_permeate, 0);

% 功率
P_pump_act = Qf_act * Pf_act / (eta_pump * 36);
Qc_act     = Qf_act - Q_permeate;
P_erd_act  = Qc_act * Pf_act * 0.92 * eta_ERD / 36;
P_ro = max(P_pump_act - P_erd_act + P_pret, 0);

% 比能耗
if Q_permeate > 0.1
    SEC = P_ro / Q_permeate;
else
    SEC = 0;
end
end
