%% Run capacity-mix and capacity-scale cases in Simulink with isolated model builds.
% Sensitivity analysis only: the baseline NE_SWRO_Acceptance.slx, baseline
% rendered scripts and baseline result files are not modified.

thisDir = fileparts(mfilename('fullpath'));
projectDir = fileparts(thisDir);
addpath(thisDir);

mixDir = fullfile(projectDir, 'results', 'acceptance', 'capacity_mix');
configDir = fullfile(mixDir, 'configs');
simDir = fullfile(mixDir, 'simulink');
scriptRoot = fullfile(mixDir, 'simulink_scripts');
workDir = fullfile(mixDir, 'simulink_work');
if ~isfolder(simDir), mkdir(simDir); end
if ~isfolder(workDir), mkdir(workDir); end
% Keep all intermediate model/cache artefacts inside workDir (never project root).
cd(workDir);

modelName = 'NE_SWRO_CapacityMix';
modelPath = fullfile(workDir, [modelName '.slx']);

caseNames = {'mix_pv000', 'mix_pv025', 'mix_pv040', 'mix_pv060', ...
    'mix_pv075', 'mix_pv100', 'scale_1200', 'scale_1800'};

names = {'sim_p_pv','sim_p_wind','sim_p_re_available','sim_p_re', ...
    'sim_p_export_curtail','sim_p_ro_baseline','sim_p_ro', ...
    'sim_p_bess','sim_p_curtail','sim_p_grid','sim_soc','sim_tank', ...
    'sim_q_perm','sim_sec','sim_tds_perm','sim_forecast','sim_power_residual', ...
    'sim_pressure','sim_recovery','sim_objective','sim_water_shortage', ...
    'sim_soh','sim_throughput','sim_p_bess_loss','sim_p_bess_aux'};
columns = {'p_pv_kw','p_wind_kw','p_re_available_kw','p_re_kw', ...
    'p_export_curtail_kw','p_ro_baseline_kw','p_ro_kw', ...
    'p_bess_kw','p_curtail_kw','p_grid_kw','soc_next','tank_next_m3', ...
    'permeate_m3_h','sec_kwh_m3','permeate_tds_mg_l','forecast_kw', ...
    'power_balance_residual_kw','pressure_bar','recovery','objective', ...
    'water_shortage_m3','soh_next','throughput_next_kwh', ...
    'p_bess_loss_kw','p_bess_aux_kw'};

totalTimer = tic;
caseMeta = cell(numel(caseNames), 1);

for k = 1:numel(caseNames)
    name = caseNames{k};
    caseTimer = tic;
    record = struct('case', name, 'status', 'FAILED', 'rows', 0, 'elapsed_s', 0, ...
        'top_level_blocks', 0, 'step_s', 0, 'stop_time_s', 0, 'message', '');
    try
        cfgPath = fullfile(configDir, [name '.json']);
        if ~isfile(cfgPath)
            error('Config not found: %s', cfgPath);
        end
        scriptDir = fullfile(scriptRoot, name);
        render_config_scripts(cfgPath, scriptDir);
        buildInfo = build_capacity_mix_model(modelName, scriptDir, modelPath);

        meta = init_acceptance('annual_8760');
        load_system(modelPath);
        set_param(modelName, 'FixedStep', num2str(meta.step_s), ...
            'StopTime', num2str(meta.stop_time_s));
        fprintf('Running capacity-mix case %s (%d points, step %.0f s)...\n', ...
            name, meta.n_points, meta.step_s);
        simOut = sim(modelName);

        firstTs = simOut.get(names{1});
        time_s = firstTs.Time(:);
        resultTable = table(time_s);
        for i = 1:numel(names)
            ts = simOut.get(names{i});
            resultTable.(columns{i}) = ts.Data(:);
        end
        csvPath = fullfile(simDir, [name '_timeseries.csv']);
        writetable(resultTable, csvPath);
        save(fullfile(simDir, [name '_results.mat']), 'resultTable', 'meta');
        close_system(modelName, 0);

        record.status = 'PASS';
        record.rows = height(resultTable);
        record.elapsed_s = toc(caseTimer);
        record.top_level_blocks = buildInfo.top_level_blocks;
        record.step_s = meta.step_s;
        record.stop_time_s = meta.stop_time_s;
        record.message = sprintf('Saved %s', csvPath);
        fprintf('Case %s done: %d rows, %.1f s\n', name, record.rows, record.elapsed_s);
    catch ME
        record.status = 'FAILED';
        record.elapsed_s = toc(caseTimer);
        record.message = char(getReport(ME, 'basic', 'hyperlinks', 'off'));
        fprintf('Case %s FAILED: %s\n', name, ME.message);
        if bdIsLoaded(modelName)
            close_system(modelName, 0);
        end
    end
    caseMeta{k} = record;
end

runMeta = struct( ...
    'generated_at_utc', char(datetime('now', 'TimeZone', 'UTC', 'Format', 'yyyy-MM-dd''T''HH:mm:ss''Z''')), ...
    'matlab_version', version, ...
    'model_name', modelName, ...
    'model_path', modelPath, ...
    'output_signal_count', numel(names), ...
    'total_elapsed_s', toc(totalTimer), ...
    'cases', [caseMeta{:}]);
fid = fopen(fullfile(mixDir, 'simulink_run_meta.json'), 'w');
if fid < 0
    error('Cannot write simulink_run_meta.json');
end
fwrite(fid, jsonencode(runMeta, 'PrettyPrint', true));
fclose(fid);
fprintf('Capacity-mix Simulink runs completed in %.1f s.\n', toc(totalTimer));
cd(projectDir);
