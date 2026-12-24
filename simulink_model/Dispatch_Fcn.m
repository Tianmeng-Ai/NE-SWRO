function [P_ro_cmd, P_bess_cmd] = Dispatch_Fcn(P_RE, SOC)
%Dispatch_Fcn  功率调度逻辑 (Simulink MATLAB Function)
%   策略: 功率平滑调度 — 移动平均跟踪 + 储能缓冲
%   输入: P_RE — 新能源总出力 (kW), SOC — 当前储能SOC
%   输出: P_ro_cmd — 海淡功率指令 (kW), P_bess_cmd — 储能功率指令 (kW, 正充负放)

% 参数
P_ro_design = 1500;     % 海淡设计功率 (kW)
P_ro_min    = 300;      % 海淡最低功率 (kW)
P_ro_max    = 1800;     % 海淡最大功率 (kW)
P_bess_max  = 2000;     % 储能最大功率 (kW)
SOC_min     = 0.10;
SOC_max     = 0.90;
SOC_target  = 0.50;
E_rated     = 5000;     % 储能容量 (kWh)

% 用持久变量实现简易移动平均 (窗口=6步, 秒级)
persistent P_buffer counter
if isempty(P_buffer)
    P_buffer = zeros(1, 3600);  % 1小时缓冲 (1秒步长)
    counter = 0;
end

counter = counter + 1;
idx = mod(counter - 1, 3600) + 1;
P_buffer(idx) = P_RE;

% 移动平均 (取最近3600点的均值)
P_target = mean(P_buffer);

% 限幅
P_target = max(P_ro_min, min(P_ro_max, P_target));

% 功率差值
P_diff = P_RE - P_target;

if P_diff > 0
    % 新能源出力高于目标
    P_ro_cmd = P_target;
    % 余电充储能
    if SOC < SOC_max
        max_charge = min(P_bess_max, (SOC_max - SOC) * E_rated);
        P_bess_cmd = min(P_diff, max_charge);
    else
        P_bess_cmd = 0;
    end
    
elseif P_diff < 0
    % 新能源出力低于目标, 储能补充
    deficit = abs(P_diff);
    if SOC > SOC_min
        max_discharge = min(P_bess_max, (SOC - SOC_min) * E_rated);
        P_bess_cmd = -min(deficit, max_discharge);
    else
        P_bess_cmd = 0;
    end
    
    % 实际可供给海淡的功率
    P_available = P_RE - P_bess_cmd;
    if P_available >= P_ro_min
        P_ro_cmd = min(P_available, P_ro_max);
    else
        P_ro_cmd = 0;
        P_bess_cmd = 0;
    end
else
    P_ro_cmd = P_target;
    P_bess_cmd = 0;
end

% 确保非负
P_ro_cmd = max(P_ro_cmd, 0);
end
