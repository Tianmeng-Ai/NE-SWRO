%% Run all acceptance scenarios (5 x 24 h + annual 8760 h) and export traceable CSV/MAT evidence.

thisDir = fileparts(mfilename('fullpath'));
projectDir = fileparts(thisDir);
cd(thisDir);
modelName = 'NE_SWRO_Acceptance';

% Always render scripts from config and rebuild to prevent .m/.slx divergence.
render_acceptance_scripts;
build_acceptance_model;

scenarioNames = {'summer_clear','summer_cloudy','winter_gusty', ...
    'transition_variable','extreme_cutout','annual_8760'};
resultDir = fullfile(projectDir, 'results', 'acceptance', 'simulink');
if ~isfolder(resultDir), mkdir(resultDir); end

for s = 1:numel(scenarioNames)
    scenario = scenarioNames{s};
    meta = init_acceptance(scenario);
    load_system(modelName);
    set_param(modelName, 'FixedStep', num2str(meta.step_s), ...
        'StopTime', num2str(meta.stop_time_s));
    fprintf('Running %s (%d points, step %.0f s)...\n', scenario, meta.n_points, meta.step_s);
    simOut = sim(modelName);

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

    firstTs = simOut.get(names{1});
    time_s = firstTs.Time(:);
    resultTable = table(time_s);
    for i = 1:numel(names)
        ts = simOut.get(names{i});
        resultTable.(columns{i}) = ts.Data(:);
    end
    csvPath = fullfile(resultDir, [scenario '_timeseries.csv']);
    writetable(resultTable, csvPath);
    save(fullfile(resultDir, [scenario '_results.mat']), 'resultTable', 'meta');
    fprintf('Saved %s (%d rows)\n', csvPath, height(resultTable));
    close_system(modelName, 0);
end

fprintf('All Simulink acceptance scenarios completed.\n');
