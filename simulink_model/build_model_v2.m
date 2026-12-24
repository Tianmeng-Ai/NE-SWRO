%% build_model_v2.m — 新能源耦合海水淡化 Simulink 模型 (修正版v3)
%  关键: 先设置MATLAB Function代码(定义端口), 再连线

modelName = 'NE_SWRO_System';
fprintf('=== 搭建 Simulink 模型: %s ===\n', modelName);

% 关闭已有模型
if bdIsLoaded(modelName)
    save_system(modelName, [], 'OverwriteIfChangedOnDisk', true);
    close_system(modelName, 0);
end

new_system(modelName);
open_system(modelName);

set_param(modelName, ...
    'Solver', 'ode4', ...
    'FixedStep', '1', ...
    'StopTime', '86400', ...
    'SaveTime', 'on', ...
    'SaveOutput', 'on');

%% ======== Step 1: 创建所有块 (不连线) ========
fprintf('[Step 1] 创建块...\n');

% 气象输入
add_block('simulink/Sources/From Workspace', [modelName '/Irradiance'], ...
    'VariableName', 'ts_irradiance', 'Position', [30, 60, 170, 80]);
add_block('simulink/Sources/From Workspace', [modelName '/AmbTemp'], ...
    'VariableName', 'ts_ambient_temp', 'Position', [30, 120, 170, 140]);
add_block('simulink/Sources/From Workspace', [modelName '/WindSpd'], ...
    'VariableName', 'ts_wind_hub', 'Position', [30, 180, 170, 200]);
add_block('simulink/Sources/From Workspace', [modelName '/FeedTemp'], ...
    'VariableName', 'ts_feed_temp', 'Position', [30, 240, 170, 260]);
add_block('simulink/Sources/From Workspace', [modelName '/FeedTDS'], ...
    'VariableName', 'ts_feed_tds', 'Position', [30, 300, 170, 320]);

% MATLAB Function 块 (先创建, 代码稍后设置)
add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/PV_Model'], ...
    'Position', [250, 40, 440, 120]);
add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/PMS_Dispatch'], ...
    'Position', [560, 320, 760, 420]);
add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/BESS_Model'], ...
    'Position', [820, 350, 1020, 430]);
add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/RO_Model'], ...
    'Position', [820, 80, 1040, 220]);

% 风电 Lookup Table
v_bp = [0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 20, 25, 26];
P_wt = [0, 0, 55, 125, 235, 390, 600, 870, 1200, 1590, 2000, 2000, 2000, 2000, 2000, 2000, 0];
P_wt_total = P_wt * 3 * 0.97 * 0.96 * 0.95;
add_block('simulink/Lookup Tables/n-D Lookup Table', [modelName '/Wind_LUT'], ...
    'NumberOfTableDimensions', '1', ...
    'BreakpointsForDimension1', mat2str(v_bp), ...
    'Table', mat2str(P_wt_total), ...
    'InterpMethod', 'Linear point-slope', ...
    'ExtrapMethod', 'Clip', ...
    'Position', [250, 165, 440, 215]);

% 新能源求和
add_block('simulink/Math Operations/Sum', [modelName '/Sum_RE'], ...
    'Inputs', '++', 'Position', [500, 85, 530, 115]);

% SOC 积分器
add_block('simulink/Continuous/Integrator', [modelName '/SOC_Int'], ...
    'InitialCondition', '0.50', ...
    'UpperSaturationLimit', '0.95', ...
    'LowerSaturationLimit', '0.05', ...
    'Position', [1070, 380, 1120, 410]);

% To Workspace
add_block('simulink/Sinks/To Workspace', [modelName '/Out_Ppv'], ...
    'VariableName', 'sim_P_pv', 'Position', [500, 35, 590, 55]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_Pwind'], ...
    'VariableName', 'sim_P_wind', 'Position', [500, 220, 590, 240]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_Pre'], ...
    'VariableName', 'sim_P_re', 'Position', [560, 85, 650, 105]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_Pro'], ...
    'VariableName', 'sim_P_ro', 'Position', [1090, 120, 1180, 140]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_Qp'], ...
    'VariableName', 'sim_Q_permeate', 'Position', [1090, 160, 1180, 180]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_SEC'], ...
    'VariableName', 'sim_SEC', 'Position', [1090, 200, 1180, 220]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_Pbess'], ...
    'VariableName', 'sim_P_bess', 'Position', [1090, 350, 1180, 370]);
add_block('simulink/Sinks/To Workspace', [modelName '/Out_SOC'], ...
    'VariableName', 'sim_SOC', 'Position', [1160, 383, 1250, 403]);

% Scope
add_block('simulink/Sinks/Scope', [modelName '/Scope_Main'], ...
    'Position', [1250, 100, 1300, 250]);

fprintf('  ✓ 所有块创建完成\n');

%% ======== Step 2: 设置 MATLAB Function 代码 (定义端口) ========
fprintf('[Step 2] 设置 MATLAB Function 代码...\n');

rt = sfroot;

fcn_blocks = {
    'PV_Model',      'pv_simfcn.m';
    'BESS_Model',    'bess_simfcn.m';
    'RO_Model',      'ro_simfcn.m';
    'PMS_Dispatch',  'pms_simfcn.m'
};

for i = 1:size(fcn_blocks, 1)
    blk_name = fcn_blocks{i,1};
    src_file = fcn_blocks{i,2};
    try
        blk = rt.find('-isa', 'Stateflow.EMChart', 'Path', [modelName '/' blk_name]);
        if ~isempty(blk)
            code = fileread(src_file);
            blk.Script = code;
            fprintf('  ✓ %s 代码设置完成\n', blk_name);
        else
            fprintf('  ⚠ 未找到 %s\n', blk_name);
        end
    catch e
        fprintf('  ✗ %s 失败: %s\n', blk_name, e.message);
    end
end

% 保存一次让端口更新
save_system(modelName);

%% ======== Step 3: 连线 (端口已由函数签名定义) ========
fprintf('[Step 3] 连线...\n');

% 气象 → PV (Irr=1, Tamb=2, Wind=3)
add_line(modelName, 'Irradiance/1', 'PV_Model/1');
add_line(modelName, 'AmbTemp/1', 'PV_Model/2');
add_line(modelName, 'WindSpd/1', 'PV_Model/3');

% 气象 → Wind LUT
add_line(modelName, 'WindSpd/1', 'Wind_LUT/1');

% PV + Wind → Sum_RE
add_line(modelName, 'PV_Model/1', 'Sum_RE/1');
add_line(modelName, 'Wind_LUT/1', 'Sum_RE/2');

% Sum_RE → PMS (P_RE=1, SOC=2)
add_line(modelName, 'Sum_RE/1', 'PMS_Dispatch/1');
add_line(modelName, 'SOC_Int/1', 'PMS_Dispatch/2');

% PMS → RO (P_avail=1, T_feed=2, TDS_feed=3)
add_line(modelName, 'PMS_Dispatch/1', 'RO_Model/1');
add_line(modelName, 'FeedTemp/1', 'RO_Model/2');
add_line(modelName, 'FeedTDS/1', 'RO_Model/3');

% PMS → BESS (P_cmd=1, SOC=2)
add_line(modelName, 'PMS_Dispatch/2', 'BESS_Model/1');
add_line(modelName, 'SOC_Int/1', 'BESS_Model/2');

% BESS → SOC积分器
add_line(modelName, 'BESS_Model/2', 'SOC_Int/1');

% To Workspace 连线
add_line(modelName, 'PV_Model/1', 'Out_Ppv/1');
add_line(modelName, 'Wind_LUT/1', 'Out_Pwind/1');
add_line(modelName, 'Sum_RE/1', 'Out_Pre/1');
add_line(modelName, 'RO_Model/1', 'Out_Qp/1');
add_line(modelName, 'RO_Model/2', 'Out_SEC/1');
add_line(modelName, 'RO_Model/3', 'Out_Pro/1');
add_line(modelName, 'BESS_Model/1', 'Out_Pbess/1');
add_line(modelName, 'SOC_Int/1', 'Out_SOC/1');

% Scope
add_line(modelName, 'Sum_RE/1', 'Scope_Main/1');

fprintf('  ✓ 所有连线完成\n');

%% ======== 保存 ========
save_system(modelName);
fprintf('\n=== 模型 %s.slx 搭建完成 ===\n', modelName);
