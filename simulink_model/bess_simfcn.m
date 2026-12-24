function [P_actual, SOC_rate] = bess_simfcn(P_cmd, SOC)
%#codegen
% bess_simfcn — 电池储能系统充放电模型
%   P_cmd:    功率指令 (kW, 正=充电, 负=放电)
%   SOC:      当前荷电状态 (0~1)
%   P_actual: 实际执行功率 (kW)
%   SOC_rate: SOC变化率 (1/s)

E_rated = 5000;     % 额定容量 (kWh)
P_rated = 2000;     % 额定功率 (kW)
SOC_min = 0.10;
SOC_max = 0.90;
eta_ch  = 0.95;
eta_dis = 0.95;
C_max   = 1.0;

SOC_rate = 0;

if P_cmd > 0
    % 充电
    headroom = (SOC_max - SOC) * E_rated;
    max_p = min([P_rated, C_max * E_rated, headroom]);
    max_p = max(max_p, 0);
    P_actual = min(P_cmd, max_p);
    SOC_rate = P_actual * eta_ch / E_rated / 3600;

elseif P_cmd < 0
    % 放电
    available = (SOC - SOC_min) * E_rated;
    max_p = min([P_rated, C_max * E_rated, available]);
    max_p = max(max_p, 0);
    P_actual = max(P_cmd, -max_p);
    SOC_rate = P_actual / eta_dis / E_rated / 3600;

else
    P_actual = 0;
    SOC_rate = 0;
end
end
