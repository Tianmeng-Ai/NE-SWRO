function [P_actual, SOC_rate] = BESS_Fcn(P_cmd, SOC)
%BESS_Fcn  电池储能系统充放电模型 (Simulink MATLAB Function)
%   输入: P_cmd — 功率指令 (kW, 正=充电, 负=放电)
%         SOC  — 当前荷电状态
%   输出: P_actual — 实际功率 (kW, 正=充电, 负=放电)
%          SOC_rate — SOC变化率 (1/s)

% 参数
E_rated = 5000;     % 额定容量 (kWh)
P_rated = 2000;     % 额定功率 (kW)
SOC_min = 0.10;
SOC_max = 0.90;
eta_ch  = 0.95;     % 充电效率
eta_dis = 0.95;     % 放电效率
C_max   = 1.0;      % 最大倍率

SOC_rate = 0;       % 默认

if P_cmd > 0
    % 充电
    max_charge = min([P_rated, C_max * E_rated, ...
                      (SOC_max - SOC) * E_rated * 3600]);
    max_charge = max(max_charge, 0);
    P_actual = min(P_cmd, max_charge);
    % SOC变化率 (1/s): P(kW) * eta / E(kWh) / 3600
    SOC_rate = P_actual * eta_ch / (E_rated * 3600);
    
elseif P_cmd < 0
    % 放电
    max_discharge = min([P_rated, C_max * E_rated, ...
                         (SOC - SOC_min) * E_rated * 3600]);
    max_discharge = max(max_discharge, 0);
    P_actual = max(P_cmd, -max_discharge);
    SOC_rate = P_actual / (eta_dis * E_rated * 3600);
else
    P_actual = 0;
    SOC_rate = 0;
end
end
