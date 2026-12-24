function P_pv = pv_simfcn(Irr, Tamb, Wind)
%#codegen
% pv_simfcn — 光伏阵列出力模型 (Simulink MATLAB Function)
%   Irr:   太阳辐照度 (W/m²)
%   Tamb:  环境温度 (°C)
%   Wind:  风速 (m/s)
%   P_pv:  光伏输出功率 (kW)

P_rated   = 532.8;    % 阵列额定功率 (kW)
G_stc     = 1000;     % STC辐照度
T_stc     = 25;       % STC温度
NOCT      = 45;       % 额定工作温度
alpha_p   = -0.0035;  % 功率温度系数 (1/°C)
eta_sys   = 0.894;    % 系统综合效率

% 电池温度
T_cell = Tamb + (NOCT - 20) / 800 * Irr * max(1 - 0.1 * Wind, 0.5);

% 辐照度比
g_ratio = Irr / G_stc;

% 温度修正因子
temp_factor = 1 + alpha_p * (T_cell - T_stc);

% 输出功率
P_pv = P_rated * g_ratio * temp_factor * eta_sys;

% 非负约束
P_pv = max(P_pv, 0);
end
