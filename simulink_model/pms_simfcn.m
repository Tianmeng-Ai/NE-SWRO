function [P_ro_cmd, P_bess_cmd] = pms_simfcn(P_RE, SOC)
%#codegen
% pms_simfcn — 功率管理调度策略 (简化版: 无持久变量)

P_ro_des = 1500;
P_ro_min = 300;
P_ro_max = 1800;
P_bess_m = 2000;
SOC_min  = 0.10;
SOC_max  = 0.90;
E_rated  = 5000;

% 简化调度: 直接用P_RE作为目标
P_target = min(max(P_RE, P_ro_min), P_ro_max);
P_diff = P_RE - P_target;

if P_diff > 0
    P_ro_cmd = P_target;
    if SOC < SOC_max
        ch_max = min(P_bess_m, (SOC_max - SOC) * E_rated);
        P_bess_cmd = min(P_diff, ch_max);
    else
        P_bess_cmd = 0;
    end
elseif P_diff < 0
    deficit = abs(P_diff);
    if SOC > SOC_min
        dis_max = min(P_bess_m, (SOC - SOC_min) * E_rated);
        P_bess_cmd = -min(deficit, dis_max);
    else
        P_bess_cmd = 0;
    end
    P_avail = P_RE - P_bess_cmd;
    if P_avail >= P_ro_min
        P_ro_cmd = min(P_avail, P_ro_max);
    else
        P_ro_cmd = 0;
        P_bess_cmd = 0;
    end
else
    P_ro_cmd = P_target;
    P_bess_cmd = 0;
end
P_ro_cmd = max(P_ro_cmd, 0);
end
