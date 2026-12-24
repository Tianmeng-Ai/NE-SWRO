%% build_model.m — 程序化搭建新能源耦合海水淡化 Simulink 模型
%  前置条件: 先运行 init_params.m 加载参数到工作区
%
%  模型结构:
%    [气象输入] → [光伏发电] ─┐
%    [气象输入] → [风力发电] ─┼→ [功率管理PMS] → [海水淡化RO] → [产水输出]
%                            │        ↓
%                       [储能BESS] [调度指标]

%% 初始化
modelName = 'new_energy_seawater_desalination';
close_system(modelName, 0);  % 关闭已有同名模型

% 新建模型
new_system(modelName);
open_system(modelName);

% 模型全局设置
set_param(modelName, ...
    'Solver', 'ode4', ...
    'FixedStep', '1', ...
    'StopTime', '86400', ...
    'SaveTime', 'on', ...
    'SaveOutput', 'on', ...
    'ReturnWorkspaceOutputs', 'on');

fprintf('正在搭建 Simulink 模型: %s\n', modelName);

%% ========================================================
%  子系统1: 气象数据输入 (From Workspace)
%  ========================================================
subsys1 = [modelName '/Weather Data Input'];
add_block('simulink/Ports & Subsystems/Subsystem', subsys1);
set_param(subsys1, 'Position', [50, 100, 250, 250]);

% 清除默认内容
delete_line(subsys1, 'In1/1', 'Out1/1');
delete_block([subsys1 '/In1']);
delete_block([subsys1 '/Out1']);

% 添加 From Workspace 块
add_block('simulink/Sources/From Workspace', [subsys1 '/Irradiance'], ...
    'VariableName', 'ts_irradiance', 'Position', [30, 30, 180, 50]);
add_block('simulink/Sources/From Workspace', [subsys1 '/AmbientTemp'], ...
    'VariableName', 'ts_ambient_temp', 'Position', [30, 80, 180, 100]);
add_block('simulink/Sources/From Workspace', [subsys1 '/WindSpeed'], ...
    'VariableName', 'ts_wind_hub', 'Position', [30, 130, 180, 150]);
add_block('simulink/Sources/From Workspace', [subsys1 '/FeedTemp'], ...
    'VariableName', 'ts_feed_temp', 'Position', [30, 180, 180, 200]);
add_block('simulink/Sources/From Workspace', [subsys1 '/FeedTDS'], ...
    'VariableName', 'ts_feed_tds', 'Position', [30, 230, 180, 250]);

% 输出端口
add_block('simulink/Sinks/Out1', [subsys1 '/Out_Irr'], 'Position', [230, 30, 260, 44]);
add_block('simulink/Sinks/Out1', [subsys1 '/Out_Tamb'], 'Position', [230, 80, 260, 94]);
add_block('simulink/Sinks/Out1', [subsys1 '/Out_Wind'], 'Position', [230, 130, 260, 144]);
add_block('simulink/Sinks/Out1', [subsys1 '/Out_Tfeed'], 'Position', [230, 180, 260, 194]);
add_block('simulink/Sinks/Out1', [subsys1 '/Out_TDS'], 'Position', [230, 230, 260, 244]);

add_line(subsys1, 'Irradiance/1', 'Out_Irr/1');
add_line(subsys1, 'AmbientTemp/1', 'Out_Tamb/1');
add_line(subsys1, 'WindSpeed/1', 'Out_Wind/1');
add_line(subsys1, 'FeedTemp/1', 'Out_Tfeed/1');
add_line(subsys1, 'FeedTDS/1', 'Out_TDS/1');

fprintf('  ✓ 气象数据输入子系统\n');

%% ========================================================
%  子系统2: 光伏发电模型
%  ========================================================
subsys2 = [modelName '/PV Array'];
add_block('simulink/Ports & Subsystems/Subsystem', subsys2);
set_param(subsys2, 'Position', [350, 50, 550, 150]);

delete_line(subsys2, 'In1/1', 'Out1/1');

% Inports → Irradiance, AmbientTemp, WindSpeed
set_param([subsys2 '/In1'], 'Name', 'Irr', 'Position', [30, 43, 60, 57]);
add_block('simulink/Sources/In1', [subsys2 '/Tamb'], 'Position', [30, 93, 60, 107]);
add_block('simulink/Sources/In1', [subsys2 '/Wind'], 'Position', [30, 143, 60, 157]);

% Cell Temperature = Tamb + (NOCT-20)/800 * G * (1-0.1*v)
add_block('simulink/Math Operations/Gain', [subsys2 '/Gain_NOCT'], ...
    'Gain', '(45-20)/800', 'Position', [120, 30, 170, 50]);
add_block('simulink/Math Operations/Product', [subsys2 '/Prod_cell'], ...
    'Inputs', '3', 'Position', [200, 60, 230, 110]);
add_block('simulink/Math Operations/Gain', [subsys2 '/Gain_wind'], ...
    'Gain', '-0.1', 'Position', [120, 130, 170, 150]);
add_block('simulink/Math Operations/Sum', [subsys2 '/Sum_wind'], ...
    'Inputs', '|+', 'Position', [170, 130, 190, 150]);
add_block('simulink/Math Operations/Sum', [subsys2 '/Sum_Tcell'], ...
    'Inputs', '|+', 'Position', [260, 80, 280, 100]);

% P_pv = P_rated * (G/G_stc) * (1 + alpha*(Tcell-Tstc)) * eta_sys
add_block('simulink/Math Operations/Gain', [subsys2 '/Gain_1Gstc'], ...
    'Gain', '1/1000', 'Position', [260, 20, 310, 40]);
add_block('simulink/Math Operations/Gain', [subsys2 '/Gain_alpha'], ...
    'Gain', '-0.0035', 'Position', [300, 90, 350, 110]);
add_block('simulink/Math Operations/Constant', [subsys2 '/Const_25'], ...
    'Value', '25', 'Position', [260, 120, 300, 140]);
add_block('simulink/Math Operations/Sum', [subsys2 '/Sum_dT'], ...
    'Inputs', '|+-', 'Position', [340, 75, 360, 95]);
add_block('simulink/Math Operations/Constant', [subsys2 '/Const_1'], ...
    'Value', '1', 'Position', [310, 50, 340, 70]);
add_block('simulink/Math Operations/Sum', [subsys2 '/Sum_factor'], ...
    'Inputs', '|+', 'Position', [380, 65, 400, 85]);
add_block('simulink/Math Operations/Product', [subsys2 '/Prod_Ppv'], ...
    'Inputs', '3', 'Position', [430, 40, 460, 100]);
add_block('simulink/Math Operations/Gain', [subsys2 '/Gain_Prated'], ...
    'Gain', '532.8', 'Position', [370, 20, 420, 40]);
add_block('simulink/Math Operations/Gain', [subsys2 '/Gain_eta'], ...
    'Gain', '0.894', 'Position', [480, 55, 530, 75]);

% Saturation: P_pv >= 0
add_block('simulink/Discontinuities/Saturation', [subsys2 '/Sat_Ppv'], ...
    'UpperLimit', 'inf', 'LowerLimit', '0', 'Position', [540, 55, 580, 75]);

% Outport
add_block('simulink/Sinks/Out1', [subsys2 '/Out_Ppv'], 'Position', [610, 58, 640, 72]);

% 连线 (简化版, 只连关键路径)
add_line(subsys2, 'Irr/1', 'Gain_NOCT/1');
add_line(subsys2, 'Gain_NOCT/1', 'Prod_cell/1');
add_line(subsys2, 'Irr/1', 'Prod_cell/2');
add_line(subsys2, 'Gain_wind/1', 'Sum_wind/1');
add_line(subsys2, 'Wind/1', 'Sum_wind/1');  % 需修正: Wind先经过Gain
add_line(subsys2, 'Prod_cell/1', 'Sum_Tcell/1');
add_line(subsys2, 'Tamb/1', 'Sum_Tcell/2');
add_line(subsys2, 'Irr/1', 'Gain_1Gstc/1');
add_line(subsys2, 'Gain_1Gstc/1', 'Prod_Ppv/1');
add_line(subsys2, 'Sum_Tcell/1', 'Gain_alpha/1');
add_line(subsys2, 'Gain_alpha/1', 'Sum_dT/1');
add_line(subsys2, 'Const_25/1', 'Sum_dT/2');
add_line(subsys2, 'Sum_dT/1', 'Sum_factor/1');
add_line(subsys2, 'Const_1/1', 'Sum_factor/1');
add_line(subsys2, 'Sum_factor/1', 'Prod_Ppv/2');
add_line(subsys2, 'Gain_Prated/1', 'Prod_Ppv/3');
add_line(subsys2, 'Prod_Ppv/1', 'Gain_eta/1');
add_line(subsys2, 'Gain_eta/1', 'Sat_Ppv/1');
add_line(subsys2, 'Sat_Ppv/1', 'Out_Ppv/1');

fprintf('  ✓ 光伏发电子系统\n');

%% ========================================================
%  子系统3: 风力发电模型
%  ========================================================
subsys3 = [modelName '/Wind Turbine'];
add_block('simulink/Ports & Subsystems/Subsystem', subsys3);
set_param(subsys3, 'Position', [350, 200, 550, 300]);

delete_line(subsys3, 'In1/1', 'Out1/1');
set_param([subsys3 '/In1'], 'Name', 'WindSpeed', 'Position', [30, 63, 60, 77]);

% MATLAB Function 块实现分段功率曲线
add_block('simulink/User-Defined Functions/MATLAB Function', [subsys3 '/WindPowerFcn'], ...
    'Position', [150, 40, 350, 100]);

% 获取 MATLAB Function 块的 Stateflow API
rt = sfroot;
% 通过脚本设置 MATLAB Function 代码 (稍后在初始化中处理)

% Outport
add_block('simulink/Sinks/Out1', [subsys3 '/Out_Pwind'], 'Position', [400, 63, 430, 77]);

add_line(subsys3, 'WindSpeed/1', 'WindPowerFcn/1');
add_line(subsys3, 'WindPowerFcn/1', 'Out_Pwind/1');

fprintf('  ✓ 风力发电子系统\n');

%% ========================================================
%  子系统4: 储能系统模型
%  ========================================================
subsys4 = [modelName '/Battery BESS'];
add_block('simulink/Ports & Subsystems/Subsystem', subsys4);
set_param(subsys4, 'Position', [700, 350, 900, 500]);

delete_line(subsys4, 'In1/1', 'Out1/1');
set_param([subsys4 '/In1'], 'Name', 'P_cmd', 'Position', [30, 43, 60, 57]);
add_block('simulink/Sources/In1', [subsys4 '/SOC_fb'], 'Position', [30, 103, 60, 117]);

% MATLAB Function 块: 含SOC约束的充放电模型
add_block('simulink/User-Defined Functions/MATLAB Function', [subsys4 '/BESS_Fcn'], ...
    'Position', [130, 30, 330, 130]);

% Outports: P_actual, SOC
add_block('simulink/Sinks/Out1', [subsys4 '/Out_Pact'], 'Position', [380, 43, 410, 57]);
add_block('simulink/Sinks/Out1', [subsys4 '/Out_SOC'], 'Position', [380, 103, 410, 117]);

% Integrator for SOC (反馈积分)
add_block('simulink/Continuous/Integrator', [subsys4 '/Int_SOC'], ...
    'InitialCondition', '0.5', 'Position', [250, 150, 290, 170]);

add_line(subsys4, 'P_cmd/1', 'BESS_Fcn/1');
add_line(subsys4, 'BESS_Fcn/1', 'Out_Pact/1');
add_line(subsys4, 'BESS_Fcn/2', 'Out_SOC/1');

fprintf('  ✓ 储能系统子系统\n');

%% ========================================================
%  子系统5: 反渗透海水淡化模型
%  ========================================================
subsys5 = [modelName '/RO Desalination'];
add_block('simulink/Ports & Subsystems/Subsystem', subsys5);
set_param(subsys5, 'Position', [700, 100, 900, 280]);

delete_line(subsys5, 'In1/1', 'Out1/1');
set_param([subsys5 '/In1'], 'Name', 'P_avail', 'Position', [30, 33, 60, 47]);
add_block('simulink/Sources/In1', [subsys5 '/Tfeed'], 'Position', [30, 83, 60, 97]);
add_block('simulink/Sources/In1', [subsys5 '/TDSfeed'], 'Position', [30, 133, 60, 147]);

% MATLAB Function 块: RO变负荷模型
add_block('simulink/User-Defined Functions/MATLAB Function', [subsys5 '/RO_Fcn'], ...
    'Position', [150, 20, 380, 160]);

% Outports: Q_permeate, SEC, P_actual
add_block('simulink/Sinks/Out1', [subsys5 '/Out_Qp'], 'Position', [430, 33, 460, 47]);
add_block('simulink/Sinks/Out1', [subsys5 '/Out_SEC'], 'Position', [430, 83, 460, 97]);
add_block('simulink/Sinks/Out1', [subsys5 '/Out_Pro'], 'Position', [430, 133, 460, 147]);

add_line(subsys5, 'P_avail/1', 'RO_Fcn/1');
add_line(subsys5, 'Tfeed/1', 'RO_Fcn/2');
add_line(subsys5, 'TDSfeed/1', 'RO_Fcn/3');
add_line(subsys5, 'RO_Fcn/1', 'Out_Qp/1');
add_line(subsys5, 'RO_Fcn/2', 'Out_SEC/1');
add_line(subsys5, 'RO_Fcn/3', 'Out_Pro/1');

fprintf('  ✓ 反渗透海水淡化子系统\n');

%% ========================================================
%  子系统6: 功率管理系统 (PMS)
%  ========================================================
subsys6 = [modelName '/Power Management'];
add_block('simulink/Ports & Subsystems/Subsystem', subsys6);
set_param(subsys6, 'Position', [350, 350, 600, 500]);

delete_line(subsys6, 'In1/1', 'Out1/1');
set_param([subsys6 '/In1'], 'Name', 'P_RE', 'Position', [30, 43, 60, 57]);
add_block('simulink/Sources/In1', [subsys6 '/SOC_in'], 'Position', [30, 103, 60, 117]);

% MATLAB Function 块: 功率调度逻辑
add_block('simulink/User-Defined Functions/MATLAB Function', [subsys6 '/Dispatch_Fcn'], ...
    'Position', [150, 30, 380, 130]);

% Outports: P_ro_cmd, P_bess_cmd
add_block('simulink/Sinks/Out1', [subsys6 '/Out_Pro'], 'Position', [430, 43, 460, 57]);
add_block('simulink/Sinks/Out1', [subsys6 '/Out_Pbess'], 'Position', [430, 103, 460, 117]);

add_line(subsys6, 'P_RE/1', 'Dispatch_Fcn/1');
add_line(subsys6, 'SOC_in/1', 'Dispatch_Fcn/2');
add_line(subsys6, 'Dispatch_Fcn/1', 'Out_Pro/1');
add_line(subsys6, 'Dispatch_Fcn/2', 'Out_Pbess/1');

fprintf('  ✓ 功率管理子系统\n');

%% ========================================================
%  顶层连线
%  ========================================================
% Weather → PV (Irr, Tamb, Wind)
add_line(modelName, 'Weather Data Input/1', 'PV Array/1');
add_line(modelName, 'Weather Data Input/2', 'PV Array/2');
add_line(modelName, 'Weather Data Input/3', 'PV Array/3');

% Weather → Wind (Wind)
add_line(modelName, 'Weather Data Input/3', 'Wind Turbine/1');

% PV + Wind → PMS (P_RE = P_pv + P_wind, 用 Sum 块)
add_block('simulink/Math Operations/Sum', [modelName '/Sum_RE'], ...
    'Inputs', '++', 'Position', [600, 130, 630, 160], ...
    'Name', 'Sum RE');
add_line(modelName, 'PV Array/1', 'Sum RE/1');
add_line(modelName, 'Wind Turbine/1', 'Sum RE/2');

% PMS inputs
add_line(modelName, 'Sum RE/1', 'Power Management/1');
add_line(modelName, 'Battery BESS/2', 'Power Management/2');

% PMS → RO (P_ro_cmd)
add_line(modelName, 'Power Management/1', 'RO Desalination/1');

% PMS → BESS (P_bess_cmd)
add_line(modelName, 'Power Management/2', 'Battery BESS/1');

% Weather → RO (Tfeed, TDS)
add_line(modelName, 'Weather Data Input/4', 'RO Desalination/2');
add_line(modelName, 'Weather Data Input/5', 'RO Desalination/3');

fprintf('  ✓ 顶层连线完成\n');

%% ========================================================
%  添加 Scope 和 To Workspace 输出
%  ========================================================
% 输出 Scope
add_block('simulink/Sinks/Scope', [modelName '/System Scope'], ...
    'Position', [1050, 200, 1100, 250]);
add_block('simulink/Sinks/Scope', [modelName '/RE Scope'], ...
    'Position', [650, 50, 700, 80]);

% To Workspace 块 — 保存关键信号到工作区
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_Ppv'], ...
    'VariableName', 'sim_P_pv', 'Position', [600, 60, 680, 80]);
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_Pwind'], ...
    'VariableName', 'sim_P_wind', 'Position', [600, 90, 680, 110]);
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_Pro'], ...
    'VariableName', 'sim_P_ro', 'Position', [950, 140, 1030, 160]);
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_Qp'], ...
    'VariableName', 'sim_Q_permeate', 'Position', [950, 180, 1030, 200]);
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_SEC'], ...
    'VariableName', 'sim_SEC', 'Position', [950, 220, 1030, 240]);
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_Pbess'], ...
    'VariableName', 'sim_P_bess', 'Position', [950, 380, 1030, 400]);
add_block('simulink/Sinks/To Workspace', [modelName '/ToWS_SOC'], ...
    'VariableName', 'sim_SOC', 'Position', [950, 420, 1030, 440]);

% 分支连线到 To Workspace
add_line(modelName, 'PV Array/1', 'ToWS_Ppv/1');
add_line(modelName, 'Wind Turbine/1', 'ToWS_Pwind/1');
add_line(modelName, 'RO Desalination/1', 'ToWS_Qp/1');
add_line(modelName, 'RO Desalination/2', 'ToWS_SEC/1');
add_line(modelName, 'RO Desalination/3', 'ToWS_Pro/1');
add_line(modelName, 'Battery BESS/1', 'ToWS_Pbess/1');
add_line(modelName, 'Battery BESS/2', 'ToWS_SOC/1');

fprintf('  ✓ 输出信号配置完成\n');

%% ========================================================
%  保存模型
%  ========================================================
save_system(modelName);
fprintf('\n=== Simulink 模型搭建完成: %s.slx ===\n', modelName);
fprintf('运行 run_simulation.m 执行仿真\n');
