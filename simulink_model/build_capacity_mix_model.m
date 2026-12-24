function info = build_capacity_mix_model(modelName, scriptsDir, modelPath)
% Build the acceptance-grade renewable + BESS + SWRO model from scripts that
% were rendered for a specific capacity-mix config.  Identical block topology
% to build_acceptance_model.m; kept separate so the baseline .slx/.m files are
% never overwritten by sensitivity runs.

if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
if isfile(modelPath)
    delete(modelPath);
end

new_system(modelName);
set_param(modelName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '300', 'StopTime', 'acceptance_stop_time', ...
    'ReturnWorkspaceOutputs', 'on', 'SaveTime', 'on', 'SaveOutput', 'on');

% Inputs
inputs = {
    'Irradiance', 'ts_irradiance', [30 40 170 60];
    'AmbientTemp', 'ts_ambient_temp', [30 90 170 110];
    'WindSpeed', 'ts_wind_speed', [30 140 170 160];
    'FeedTemp', 'ts_feed_temp', [30 240 170 260];
    'FeedTDS', 'ts_feed_tds', [30 290 170 310];
    'WaterDemand', 'ts_water_demand', [30 340 170 360]
};
for i = 1:size(inputs, 1)
    add_block('simulink/Sources/From Workspace', [modelName '/' inputs{i,1}], ...
        'VariableName', inputs{i,2}, 'Interpolate', 'on', 'Position', inputs{i,3});
end

% Renewable models, available sum, grid-connection export limit and export curtailment
add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/PV_Model'], ...
    'Position', [230 35 420 120]);
add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/Wind_Model'], ...
    'Position', [230 135 420 195]);
add_block('simulink/Math Operations/Sum', [modelName '/Renewable_Sum'], ...
    'Inputs', '++', 'Position', [470 90 500 130]);
add_block('simulink/Discontinuities/Saturation', [modelName '/Renewable_Limit'], ...
    'LowerLimit', '0', 'UpperLimit', 'pcc_export_limit_kw', 'Position', [540 100 570 140]);
add_block('simulink/Math Operations/Sum', [modelName '/Export_Curtail'], ...
    'Inputs', '+-', 'Position', [610 160 640 200]);

% State delays
add_block('simulink/Discrete/Unit Delay', [modelName '/SOC_State'], ...
    'InitialCondition', 'soc_initial', 'SampleTime', '-1', 'Position', [710 390 760 420]);
add_block('simulink/Discrete/Unit Delay', [modelName '/Tank_State'], ...
    'InitialCondition', 'tank_initial', 'SampleTime', '-1', 'Position', [710 440 760 470]);
add_block('simulink/Discrete/Unit Delay', [modelName '/RO_Previous'], ...
    'InitialCondition', 'ro_initial', 'SampleTime', '-1', 'Position', [710 490 760 520]);
add_block('simulink/Discrete/Unit Delay', [modelName '/Forecast_State'], ...
    'InitialCondition', 'forecast_initial', 'SampleTime', '-1', 'Position', [710 540 760 570]);
add_block('simulink/Discrete/Unit Delay', [modelName '/Throughput_State'], ...
    'InitialCondition', 'throughput_initial', 'SampleTime', '-1', 'Position', [710 590 760 620]);
add_block('simulink/Sources/Constant', [modelName '/DtH'], ...
    'Value', 'acceptance_dt_h', 'Position', [710 640 760 670]);

add_block('simulink/User-Defined Functions/MATLAB Function', [modelName '/Controller_RO'], ...
    'Position', [570 70 850 350]);

% Set function scripts before connecting ports.
rt = sfroot;
charts = {
    'PV_Model', fullfile(scriptsDir, 'pv_acceptance.m');
    'Wind_Model', fullfile(scriptsDir, 'wind_acceptance.m');
    'Controller_RO', fullfile(scriptsDir, 'controller_ro_acceptance.m')
};
for i = 1:size(charts, 1)
    chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', [modelName '/' charts{i,1}]);
    if isempty(chart)
        error('MATLAB Function block not found: %s', charts{i,1});
    end
    chart.Script = fileread(charts{i,2});
end
save_system(modelName);

% Signal connections
add_line(modelName, 'Irradiance/1', 'PV_Model/1');
add_line(modelName, 'AmbientTemp/1', 'PV_Model/2');
add_line(modelName, 'WindSpeed/1', 'PV_Model/3');
add_line(modelName, 'WindSpeed/1', 'Wind_Model/1');
add_line(modelName, 'AmbientTemp/1', 'Wind_Model/2');
add_line(modelName, 'PV_Model/1', 'Renewable_Sum/1');
add_line(modelName, 'Wind_Model/1', 'Renewable_Sum/2');
add_line(modelName, 'Renewable_Sum/1', 'Renewable_Limit/1');
add_line(modelName, 'Renewable_Sum/1', 'Export_Curtail/1');
add_line(modelName, 'Renewable_Limit/1', 'Export_Curtail/2');

add_line(modelName, 'Renewable_Limit/1', 'Controller_RO/1');
add_line(modelName, 'FeedTemp/1', 'Controller_RO/2');
add_line(modelName, 'FeedTDS/1', 'Controller_RO/3');
add_line(modelName, 'WaterDemand/1', 'Controller_RO/4');
add_line(modelName, 'SOC_State/1', 'Controller_RO/5');
add_line(modelName, 'Tank_State/1', 'Controller_RO/6');
add_line(modelName, 'RO_Previous/1', 'Controller_RO/7');
add_line(modelName, 'Forecast_State/1', 'Controller_RO/8');
add_line(modelName, 'Throughput_State/1', 'Controller_RO/9');
add_line(modelName, 'DtH/1', 'Controller_RO/10');

add_line(modelName, 'Controller_RO/6', 'SOC_State/1');
add_line(modelName, 'Controller_RO/7', 'Tank_State/1');
add_line(modelName, 'Controller_RO/2', 'RO_Previous/1');
add_line(modelName, 'Controller_RO/11', 'Forecast_State/1');
add_line(modelName, 'Controller_RO/18', 'Throughput_State/1');

% Logged outputs. Controller output order follows controller_ro_acceptance.m.
outputDefs = {
    'Ppv', 'sim_p_pv', 'PV_Model/1';
    'Pwind', 'sim_p_wind', 'Wind_Model/1';
    'PreAvail', 'sim_p_re_available', 'Renewable_Sum/1';
    'Pre', 'sim_p_re', 'Renewable_Limit/1';
    'ExportCurtail', 'sim_p_export_curtail', 'Export_Curtail/1';
    'Pbase', 'sim_p_ro_baseline', 'Controller_RO/1';
    'Pro', 'sim_p_ro', 'Controller_RO/2';
    'Pbess', 'sim_p_bess', 'Controller_RO/3';
    'Pcurtail', 'sim_p_curtail', 'Controller_RO/4';
    'Pgrid', 'sim_p_grid', 'Controller_RO/5';
    'SOC', 'sim_soc', 'Controller_RO/6';
    'Tank', 'sim_tank', 'Controller_RO/7';
    'Qperm', 'sim_q_perm', 'Controller_RO/8';
    'SEC', 'sim_sec', 'Controller_RO/9';
    'TDSperm', 'sim_tds_perm', 'Controller_RO/10';
    'Forecast', 'sim_forecast', 'Controller_RO/11';
    'Residual', 'sim_power_residual', 'Controller_RO/12';
    'Pressure', 'sim_pressure', 'Controller_RO/13';
    'Recovery', 'sim_recovery', 'Controller_RO/14';
    'Objective', 'sim_objective', 'Controller_RO/15';
    'WaterShortage', 'sim_water_shortage', 'Controller_RO/16';
    'SOH', 'sim_soh', 'Controller_RO/17';
    'Throughput', 'sim_throughput', 'Controller_RO/18';
    'BessLoss', 'sim_p_bess_loss', 'Controller_RO/19';
    'BessAux', 'sim_p_bess_aux', 'Controller_RO/20'
};
for i = 1:size(outputDefs, 1)
    y = 30 + (i-1) * 28;
    add_block('simulink/Sinks/To Workspace', [modelName '/Out_' outputDefs{i,1}], ...
        'VariableName', outputDefs{i,2}, 'SaveFormat', 'Timeseries', ...
        'Position', [940 y 1050 y+18]);
    add_line(modelName, outputDefs{i,3}, ['Out_' outputDefs{i,1} '/1'], 'autorouting', 'on');
end

set_param(modelName, 'ZoomFactor', 'FitSystem');
save_system(modelName, modelPath);
info = struct('model_path', modelPath, ...
    'top_level_blocks', numel(find_system(modelName, 'SearchDepth', 1, 'Type', 'Block')), ...
    'logged_outputs', size(outputDefs, 1));
close_system(modelName, 0);
fprintf('Built %s (%d top-level blocks)\n', modelPath, info.top_level_blocks);
end
