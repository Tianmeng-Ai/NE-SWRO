function run_matlab_verification()
% Independent MATLAB re-computation and Simulink result verification for acceptance-3.0.0.
% The script does not modify the acceptance configuration or the Python/Simulink models.
% It re-computes PV/wind/RO/battery/forecast equations and all acceptance metrics from
% the saved inputs and time series, compares them with the Python summary, compares
% Python and Simulink time series, and writes JSON/figures for the report.

thisDir = fileparts(mfilename('fullpath'));
root = fileparts(thisDir);
cfgPath = fullfile(root, 'config', 'system_config.json');
cfg = jsondecode(fileread(cfgPath));
outDir = fullfile(root, 'results', 'acceptance', 'matlab');
figDir = fullfile(root, 'figures', 'matlab_verification');
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(figDir), mkdir(figDir); end

cases = {'summer_clear', 'summer_cloudy', 'winter_gusty', ...
    'transition_variable', 'extreme_cutout', 'annual_8760'};
summary = jsondecode(fileread(fullfile(root, 'results', 'acceptance', 'python', ...
    'python_acceptance_summary.json')));

verification = struct();
verification.generated_at_utc = char(datetime('now', 'TimeZone', 'UTC', ...
    'Format', 'yyyy-MM-dd''T''HH:mm:ss''Z'''));
verification.matlab_version = version;
verification.algorithm_version = string(cfg.algorithm_version);
verification.scope = 'MATLAB independent re-computation of model equations, battery states and acceptance metrics; Simulink cross-platform comparison';

%% 1. Parameter audit -------------------------------------------------------
params = {
    'pv.capacity_kw', cfg.pv.capacity_kw, 600;
    'pv.dc_system_efficiency', cfg.pv.dc_system_efficiency, 0.958;
    'pv.inverter_efficiency_rated', cfg.pv.inverter_efficiency_rated, 0.98;
    'pv.mppt_efficiency', cfg.pv.mppt_efficiency, 0.995;
    'wind.capacity_kw', cfg.wind.capacity_kw, 900;
    'wind.cut_in_m_s', cfg.wind.cut_in_m_s, 3;
    'wind.rated_m_s', cfg.wind.rated_m_s, 12;
    'wind.cut_out_m_s', cfg.wind.cut_out_m_s, 25;
    'wind.standard_air_density_kg_m3', cfg.wind.standard_air_density_kg_m3, 1.225;
    'battery.capacity_kwh', cfg.battery.capacity_kwh, 1200;
    'battery.max_power_kw', cfg.battery.max_power_kw, 400;
    'battery.soc_min', cfg.battery.soc_min, 0.15;
    'battery.soc_max', cfg.battery.soc_max, 0.90;
    'battery.soc_initial', cfg.battery.soc_initial, 0.55;
    'battery.self_discharge_rate_per_h', cfg.battery.self_discharge_rate_per_h, 1e-4;
    'battery.pcs_auxiliary_kw', cfg.battery.pcs_auxiliary_kw, 2.0;
    'battery.degradation_per_efc', cfg.battery.degradation_per_efc, 2e-5;
    'battery.degradation_floor_soh', cfg.battery.degradation_floor_soh, 0.80;
    'ro.design_power_kw', cfg.ro.design_power_kw, 360;
    'ro.min_power_kw', cfg.ro.min_power_kw, 180;
    'ro.max_power_kw', cfg.ro.max_power_kw, 420;
    'ro.design_permeate_m3_h', cfg.ro.design_permeate_m3_h, 90;
    'ro.design_pressure_bar', cfg.ro.design_pressure_bar, 65;
    'ro.design_recovery', cfg.ro.design_recovery, 0.45;
    'ro.ramp_limit_kw_per_h', cfg.ro.ramp_limit_kw_per_h, 240;
    'water_tank.capacity_m3', cfg.water_tank.capacity_m3, 1000;
    'water_tank.reserve_min_m3', cfg.water_tank.reserve_min_m3, 100;
    'water_tank.initial_m3', cfg.water_tank.initial_m3, 650;
    'water_tank.target_m3', cfg.water_tank.target_m3, 600;
    'grid_backup.max_power_kw', cfg.grid_backup.max_power_kw, 420;
    'grid_connection.pcc_export_limit_kw', cfg.grid_connection.pcc_export_limit_kw, 1000;
    'controller.forecast_alpha', cfg.controller.forecast_alpha, 0.65;
    'controller.weights.grid', cfg.controller.weights.grid, 3.0;
    'controller.weights.stability', cfg.controller.weights.stability, 1.8;
    'controller.weights.curtailment', cfg.controller.weights.curtailment, 0.4;
    'controller.weights.battery', cfg.controller.weights.battery, 0.35;
    'controller.weights.membrane', cfg.controller.weights.membrane, 0.5;
    'controller.weights.tank', cfg.controller.weights.tank, 2.5;
    'controller.weights.sec', cfg.controller.weights.sec, 0.1;
    'acceptance.minimum_cv_suppression', cfg.acceptance.minimum_cv_suppression, 0.20;
    'acceptance.minimum_ramp_suppression', cfg.acceptance.minimum_ramp_suppression, 0.20;
    'acceptance.normal_scenario_grid_energy_share_max', cfg.acceptance.normal_scenario_grid_energy_share_max, 0.15;
};
paramAudit = repmat(struct('parameter', '', 'matlab_value', 0, 'expected_value', 0, ...
    'abs_error', 0, 'pass', false), size(params, 1), 1);
for i = 1:size(params, 1)
    actual = params{i, 2};
    expected = params{i, 3};
    paramAudit(i).parameter = params{i, 1};
    paramAudit(i).matlab_value = actual;
    paramAudit(i).expected_value = expected;
    paramAudit(i).abs_error = abs(actual - expected);
    paramAudit(i).pass = abs(actual - expected) <= 1e-9 * max(1, abs(expected));
end

derived = {
    'RO design SEC (kWh/m3)', cfg.ro.design_power_kw / cfg.ro.design_permeate_m3_h, 4.0;
    'Battery energy-to-power duration (h)', cfg.battery.capacity_kwh / cfg.battery.max_power_kw, 3.0;
    'Renewable-to-RO capacity ratio', (cfg.pv.capacity_kw + cfg.wind.capacity_kw) / cfg.ro.design_power_kw, 1500/360;
    'PCC export limit / renewable capacity', cfg.grid_connection.pcc_export_limit_kw / (cfg.pv.capacity_kw + cfg.wind.capacity_kw), 2/3;
    'Design annual water demand (m3)', 90 * 8760, 788400;
    'SOH degradation at 167.34 EFC', 1 - cfg.battery.degradation_per_efc * 167.34, 0.9966532;
};
derivedAudit = repmat(struct('quantity', '', 'value', 0, 'expected_value', 0, ...
    'abs_error', 0, 'pass', false), size(derived, 1), 1);
for i = 1:size(derived, 1)
    derivedAudit(i).quantity = derived{i, 1};
    derivedAudit(i).value = derived{i, 2};
    derivedAudit(i).expected_value = derived{i, 3};
    derivedAudit(i).abs_error = abs(derived{i, 2} - derived{i, 3});
    derivedAudit(i).pass = derivedAudit(i).abs_error <= 5e-6 * max(1, abs(derived{i, 3}));
end

%% 2. Hash and data manifest verification -----------------------------------
configRawSha = sha256_file(cfgPath);
manifestPath = fullfile(root, 'data', 'acceptance', 'manifest.json');
manifestTxt = fileread(manifestPath);
tok = regexp(manifestTxt, '"([A-Za-z0-9_]+\.csv)"\s*:\s*"([0-9a-fA-F]{64})"', 'tokens');
dataHash = repmat(struct('file', '', 'sha256', '', 'match', false), numel(tok), 1);
for i = 1:numel(tok)
    fname = tok{i}{1};
    expected = tok{i}{2};
    actual = sha256_file(fullfile(root, 'data', 'acceptance', fname));
    dataHash(i).file = fname;
    dataHash(i).sha256 = actual;
    dataHash(i).match = strcmpi(actual, expected);
end

%% 3. Per-case model, state and metric re-computation -----------------------
caseResults = cell(numel(cases), 1);
crossResults = cell(numel(cases), 1);
crossSummary = jsondecode(fileread(fullfile(root, 'results', 'acceptance', 'cross_platform_summary.json')));
signals25 = {
    'p_pv_kw', 'p_wind_kw', 'p_re_available_kw', 'p_re_kw', 'p_export_curtail_kw', ...
    'p_ro_baseline_kw', 'p_ro_kw', 'p_bess_kw', 'p_curtail_kw', 'p_grid_kw', ...
    'soc_next', 'tank_next_m3', 'permeate_m3_h', 'sec_kwh_m3', 'permeate_tds_mg_l', ...
    'forecast_kw', 'power_balance_residual_kw', 'pressure_bar', 'recovery', 'objective', ...
    'water_shortage_m3', 'p_bess_loss_kw', 'p_bess_aux_kw', 'soh_next', 'throughput_next_kwh'
};
cvFn = @(x) std(x, 1) / max(abs(mean(x)), 1e-12);
rmsFn = @(x) sqrt(mean(diff(x).^2));

for c = 1:numel(cases)
    caseName = cases{c};
    py = readtable(fullfile(root, 'results', 'acceptance', 'python', [caseName '_timeseries.csv']), ...
        'VariableNamingRule', 'preserve');
    inp = readtable(fullfile(root, 'data', 'acceptance', [caseName '.csv']), ...
        'VariableNamingRule', 'preserve');
    dt_h = median(diff(double(py.time_s))) / 3600.0;

    % --- PV power ---
    G = double(inp.irradiance_w_m2);
    Ta = double(inp.ambient_temp_c);
    vRef = double(inp.wind_speed_m_s);
    Tf = double(inp.feed_temp_c);
    Tds = double(inp.feed_tds_mg_l);
    cellTemp = Ta + (cfg.pv.noct_c - 20) / 800 * G .* max(1 - 0.1 * vRef, 0.5);
    tempFactor = max(0, 1 + cfg.pv.temp_coeff_per_c * (cellTemp - cfg.pv.t_stc_c));
    pDc = cfg.pv.capacity_kw * G / cfg.pv.g_stc_w_m2 .* tempFactor ...
        * cfg.pv.dc_system_efficiency * cfg.pv.availability;
    loadRatio = min(max(pDc / max(cfg.pv.inverter_rated_kw, 1e-9), 0), 1);
    etaInv = max(cfg.pv.inverter_min_efficiency, ...
        cfg.pv.inverter_efficiency_rated - cfg.pv.inverter_light_load_loss_coeff * (1 - loadRatio).^2);
    pPv = max(0, min(pDc .* etaInv * cfg.pv.mppt_efficiency, cfg.pv.inverter_rated_kw));

    % --- Wind power ---
    vHub = vRef * (cfg.wind.hub_height_m / cfg.wind.reference_height_m) ^ cfg.wind.shear_exponent;
    rawWind = zeros(size(vHub));
    mid = vHub >= cfg.wind.cut_in_m_s & vHub < cfg.wind.rated_m_s;
    rawWind(mid) = cfg.wind.capacity_kw * ...
        (vHub(mid).^3 - cfg.wind.cut_in_m_s^3) / (cfg.wind.rated_m_s^3 - cfg.wind.cut_in_m_s^3);
    rawWind(vHub >= cfg.wind.rated_m_s & vHub <= cfg.wind.cut_out_m_s) = cfg.wind.capacity_kw;
    rho = cfg.wind.air_pressure_pa ./ (cfg.wind.gas_constant_dry_air * (Ta + 273.15));
    pWind = max(0, min(rawWind .* (rho / cfg.wind.standard_air_density_kg_m3) * cfg.wind.availability, ...
        cfg.wind.capacity_kw));

    pAvail = pPv + pWind;
    if cfg.grid_connection.restrict_export
        pUsable = min(pAvail, cfg.grid_connection.pcc_export_limit_kw);
    else
        pUsable = pAvail;
    end
    pExportCurt = pAvail - pUsable;

    % --- RO operating point ---
    pRo = double(py.p_ro_kw);
    loadRo = pRo / cfg.ro.design_power_kw;
    tempFactorRo = min(max(exp(0.018 * (Tf - 25.0)), 0.90), 1.18);
    perm = cfg.ro.design_permeate_m3_h * loadRo .* (0.85 + 0.15 * loadRo) .* tempFactorRo;
    perm = max(perm, 1e-9);
    osmotic = 0.0007 * Tds .* (Tf + 273.15) / 298.15;
    pressure = osmotic * 1.15 + (cfg.ro.design_pressure_bar - osmotic * 1.15) .* max(loadRo, 0.01).^0.40;
    recovery = min(max(cfg.ro.design_recovery * sqrt(max(loadRo, 0)), 0.20), 0.50);
    rejection = 0.9975 - 0.00045 * max(0, 1 - loadRo) - 0.000015 * max(Tf - 25.0, 0);
    rejection = min(max(rejection, 0.995), 0.999);
    tdsPerm = Tds .* (1 - rejection);
    sec = pRo ./ perm;
    off = pRo <= 0;
    perm(off) = 0; sec(off) = 0; tdsPerm(off) = 0; pressure(off) = 0; recovery(off) = 0;

    % --- Battery SOC, SOH, loss (sequential) ---
    n = height(py);
    socCalc = zeros(n, 1); sohCalc = zeros(n, 1); lossCalc = zeros(n, 1);
    throughputCalc = zeros(n, 1); auxCalc = zeros(n, 1);
    b = cfg.battery;
    soc = b.soc_initial; throughput = 0; soh = 1.0;
    pBess = double(py.p_bess_kw);
    for k = 1:n
        capNow = b.capacity_kwh * soh;
        pb = pBess(k);
        if pb >= 0
            socRaw = soc + pb * b.charge_efficiency * dt_h / capNow;
            convLoss = pb * (1 - b.charge_efficiency);
        else
            socRaw = soc + pb / b.discharge_efficiency * dt_h / capNow;
            convLoss = (-pb) * (1 / b.discharge_efficiency - 1);
        end
        socHi = min(socRaw, b.soc_max);
        socNext = max(socHi - b.self_discharge_rate_per_h * dt_h, b.soc_min);
        selfLoss = max(0, socHi - socNext) * capNow / dt_h;
        lossCalc(k) = convLoss + selfLoss;
        throughput = throughput + abs(pb) * dt_h;
        soh = max(b.degradation_floor_soh, 1 - b.degradation_per_efc * (throughput / (2 * b.capacity_kwh)));
        socCalc(k) = socNext; sohCalc(k) = soh; throughputCalc(k) = throughput;
        auxCalc(k) = b.pcs_auxiliary_kw;
        soc = socNext;
    end

    % --- One-step EWMA forecast ---
    pRe = double(py.p_re_kw);
    forecastCalc = zeros(n, 1); f = 0;
    for k = 1:n
        f = cfg.controller.forecast_alpha * pRe(k) + (1 - cfg.controller.forecast_alpha) * f;
        forecastCalc(k) = f;
    end

    % --- Signal comparison: MATLAB recomputation vs Python time series ---
    sigDiff = struct();
    sigMax = struct();
    compareVec = @(name, a, b) max(abs(double(a(:)) - double(b(:))));
    sigMax.p_pv_kw = compareVec('p_pv_kw', pPv, py.p_pv_kw);
    sigMax.p_wind_kw = compareVec('p_wind_kw', pWind, py.p_wind_kw);
    sigMax.p_re_available_kw = compareVec('p_re_available_kw', pAvail, py.p_re_available_kw);
    sigMax.p_re_kw = compareVec('p_re_kw', pUsable, py.p_re_kw);
    sigMax.p_export_curtail_kw = compareVec('p_export_curtail_kw', pExportCurt, py.p_export_curtail_kw);
    sigMax.permeate_m3_h = compareVec('permeate_m3_h', perm, py.permeate_m3_h);
    sigMax.sec_kwh_m3 = compareVec('sec_kwh_m3', sec, py.sec_kwh_m3);
    sigMax.permeate_tds_mg_l = compareVec('permeate_tds_mg_l', tdsPerm, py.permeate_tds_mg_l);
    sigMax.pressure_bar = compareVec('pressure_bar', pressure, py.pressure_bar);
    sigMax.recovery = compareVec('recovery', recovery, py.recovery);
    sigMax.soc_next = compareVec('soc_next', socCalc, py.soc_next);
    sigMax.soh_next = compareVec('soh_next', sohCalc, py.soh_next);
    sigMax.p_bess_loss_kw = compareVec('p_bess_loss_kw', lossCalc, py.p_bess_loss_kw);
    sigMax.p_bess_aux_kw = compareVec('p_bess_aux_kw', auxCalc, py.p_bess_aux_kw);
    sigMax.throughput_next_kwh = compareVec('throughput_next_kwh', throughputCalc, py.throughput_next_kwh);
    sigMax.forecast_kw = compareVec('forecast_kw', forecastCalc, py.forecast_kw);
    % Conservation check including export curtailment
    balance = double(py.p_re_available_kw) + double(py.p_grid_kw) - double(py.p_ro_kw) ...
        - double(py.p_bess_aux_kw) - double(py.p_bess_kw) - double(py.p_curtail_kw) ...
        - double(py.p_export_curtail_kw);
    sigMax.physical_power_balance_kw = max(abs(balance));
    sigMax.export_limit_kw = max(0, max(double(py.p_re_kw)) - cfg.grid_connection.pcc_export_limit_kw);

    % --- Metrics recomputation ---
    baseRo = double(py.p_ro_baseline_kw); optRo = double(py.p_ro_kw);
    cvBase = cvFn(baseRo); cvOpt = cvFn(optRo);
    rampBase = rmsFn(baseRo); rampOpt = rmsFn(optRo);
    totalAvail = sum(double(py.p_re_available_kw)) * dt_h;
    totalUsable = sum(double(py.p_re_kw)) * dt_h;
    totalGrid = sum(double(py.p_grid_kw)) * dt_h;
    totalBusCurt = sum(double(py.p_curtail_kw)) * dt_h;
    totalExportCurt = sum(double(py.p_export_curtail_kw)) * dt_h;
    totalCurt = totalBusCurt + totalExportCurt;
    totalWater = sum(double(py.permeate_m3_h)) * dt_h;
    totalRo = sum(optRo) * dt_h;
    totalLoss = sum(double(py.p_bess_loss_kw)) * dt_h;
    totalAux = sum(double(py.p_bess_aux_kw)) * dt_h;
    totalThr = sum(abs(double(py.p_bess_kw))) * dt_h;

    m = struct();
    m.cv_baseline = cvBase;
    m.cv_optimized = cvOpt;
    m.cv_suppression = (cvBase - cvOpt) / max(cvBase, 1e-12);
    m.ramp_rms_baseline_kw = rampBase;
    m.ramp_rms_optimized_kw = rampOpt;
    m.ramp_suppression = (rampBase - rampOpt) / max(rampBase, 1e-12);
    m.renewable_available_energy_kwh = totalAvail;
    m.renewable_usable_energy_kwh = totalUsable;
    m.ro_energy_kwh = totalRo;
    m.grid_energy_kwh = totalGrid;
    m.grid_energy_share = totalGrid / max(totalRo, 1e-12);
    m.bus_curtailment_kwh = totalBusCurt;
    m.export_limit_curtailment_kwh = totalExportCurt;
    m.curtailment_kwh = totalCurt;
    m.renewable_utilization = 1 - totalCurt / max(totalAvail, 1e-12);
    m.water_production_m3 = totalWater;
    m.mean_sec_kwh_m3 = totalRo / max(totalWater, 1e-12);
    m.battery_loss_kwh = totalLoss;
    m.battery_auxiliary_kwh = totalAux;
    m.battery_throughput_kwh = totalThr;
    m.battery_equivalent_cycles = totalThr / (2 * b.capacity_kwh);
    m.battery_soh_end = sohCalc(end);
    m.water_shortage_volume_m3 = sum(double(py.water_shortage_m3)) * dt_h;
    m.max_power_balance_residual_kw = max(abs(double(py.power_balance_residual_kw)));
    m.soc_min = min(double(py.soc_next));
    m.soc_max = max(double(py.soc_next));
    m.tank_min_m3 = min(double(py.tank_next_m3));
    m.permeate_tds_max_mg_l = max(double(py.permeate_tds_mg_l));
    % Electrical quasi-steady screening recomputation
    tanRo = tan(acos(cfg.ro.station_power_factor));
    tanInv = tan(acos(cfg.pv.reactive_power_capability_pf));
    qLoad = optRo * tanRo;
    qCap = (cfg.pv.capacity_kw + cfg.wind.capacity_kw) * tanInv;
    qSup = min(qLoad, qCap);
    qGrid = qLoad - qSup;
    sGrid = sqrt(double(py.p_grid_kw).^2 + qGrid.^2);
    vll = cfg.grid_connection.voltage_level_kv * 1000;
    ssc = cfg.grid_connection.short_circuit_capacity_mva * 1e6;
    zOhm = vll^2 / ssc;
    xr = cfg.grid_connection.x_r_ratio;
    rOhm = zOhm / sqrt(1 + xr^2);
    xOhm = rOhm * xr;
    drop = (double(py.p_grid_kw) * 1000 * rOhm + qGrid * 1000 * xOhm) / vll^2;
    vpu = 1 - drop;
    pf = ones(size(sGrid));
    nz = sGrid > 1e-9;
    pf(nz) = double(py.p_grid_kw(nz)) ./ sGrid(nz);
    m.electrical_voltage_min_pu = min(vpu);
    m.electrical_voltage_max_pu = max(vpu);
    m.electrical_transformer_loading_max_pu = max(sGrid) / cfg.grid_connection.transformer_rating_kva;
    m.electrical_grid_pf_min = min(pf);
    m.electrical_reactive_margin_kvar = min(qCap - qSup);

    % Compare against Python summary metrics
    if c <= numel(summary.scenario_summaries)
        pySum = summary.scenario_summaries(c);
    else
        pySum = summary.annual_summary;
    end
    pyMetrics = pySum.metrics;
    metricNames = {
        'cv_baseline', 'cv_optimized', 'cv_suppression', 'ramp_rms_baseline_kw', ...
        'ramp_rms_optimized_kw', 'ramp_suppression', 'renewable_available_energy_kwh', ...
        'renewable_usable_energy_kwh', 'ro_energy_kwh', 'grid_energy_kwh', 'grid_energy_share', ...
        'bus_curtailment_kwh', 'export_limit_curtailment_kwh', 'curtailment_kwh', ...
        'renewable_utilization', 'water_production_m3', 'mean_sec_kwh_m3', 'battery_loss_kwh', ...
        'battery_auxiliary_kwh', 'battery_throughput_kwh', 'battery_equivalent_cycles', ...
        'battery_soh_end', 'water_shortage_volume_m3', 'max_power_balance_residual_kw', ...
        'soc_min', 'soc_max', 'tank_min_m3', 'permeate_tds_max_mg_l'
    };
    comp = repmat(struct('metric', '', 'python_value', 0, 'matlab_value', 0, ...
        'abs_error', 0, 'normalized_error', 0), numel(metricNames), 1);
    maxNorm = 0; maxAbs = 0;
    for i = 1:numel(metricNames)
        nm = metricNames{i};
        pv = double(pyMetrics.(nm));
        mv = m.(nm);
        ad = abs(pv - mv);
        nr = ad / max(abs(pv), 1e-6);
        comp(i).metric = nm;
        comp(i).python_value = pv;
        comp(i).matlab_value = mv;
        comp(i).abs_error = ad;
        comp(i).normalized_error = nr;
        maxAbs = max(maxAbs, ad); maxNorm = max(maxNorm, nr);
    end
    % Electrical screening comparison
    es = pyMetrics.electrical_screening;
    elecFields = {'voltage_pcc_min_pu', 'electrical_voltage_min_pu'; ...
        'voltage_pcc_max_pu', 'electrical_voltage_max_pu'; ...
        'transformer_loading_max_pu', 'electrical_transformer_loading_max_pu'; ...
        'grid_power_factor_min', 'electrical_grid_pf_min'; ...
        'reactive_capability_margin_kvar', 'electrical_reactive_margin_kvar'};
    maxElecDiff = 0;
    for i = 1:size(elecFields, 1)
        pv = double(es.(elecFields{i, 1}));
        mv = m.(elecFields{i, 2});
        maxElecDiff = max(maxElecDiff, abs(pv - mv));
    end

    % Check recomputation and comparison with Python
    exportLimit = cfg.grid_connection.pcc_export_limit_kw;
    exempt = any(strcmp(caseName, cfg.acceptance.grid_share_exempt_scenarios));
    checks = struct();
    checks.cv_suppression = m.cv_suppression >= cfg.acceptance.minimum_cv_suppression;
    checks.ramp_suppression = m.ramp_suppression >= cfg.acceptance.minimum_ramp_suppression;
    checks.power_balance = m.max_power_balance_residual_kw <= cfg.acceptance.power_balance_tolerance_kw;
    checks.soc_lower = m.soc_min >= b.soc_min - 1e-9;
    checks.soc_upper = m.soc_max <= b.soc_max + 1e-9;
    checks.battery_power = max(abs(double(py.p_bess_kw))) <= b.max_power_kw + 1e-9;
    checks.battery_soh_floor = min(double(py.soh_next)) >= cfg.acceptance.minimum_soh - 1e-9;
    checks.renewable_export_limit = max(double(py.p_re_kw)) <= exportLimit + cfg.acceptance.export_limit_tolerance_kw;
    checks.reverse_power_flow = (cfg.grid_connection.allow_reverse_flow || min(double(py.p_grid_kw)) >= -1e-9);
    opt = double(py.p_ro_kw);
    checks.ro_operating_range = all((opt == 0) | ((opt >= cfg.ro.min_power_kw - 1e-9) & (opt <= cfg.ro.max_power_kw + 1e-9)));
    checks.ro_ramp = max(abs(diff(opt))) <= cfg.ro.ramp_limit_kw_per_h * dt_h + 1e-9;
    checks.water_quality = m.permeate_tds_max_mg_l <= cfg.ro.permeate_tds_limit_mg_l + 1e-9;
    checks.tank_reserve = m.tank_min_m3 >= cfg.water_tank.reserve_min_m3 - 1e-9;
    checks.water_shortage = max(double(py.water_shortage_m3)) <= 1e-9;
    checks.grid_energy_share = exempt || (m.grid_energy_share <= cfg.acceptance.normal_scenario_grid_energy_share_max + 1e-9);
    checkNames = fieldnames(checks);
    checksMatch = true;
    mismatchedChecks = {};
    for i = 1:numel(checkNames)
        nm = checkNames{i};
        pyVal = logical(pySum.checks.(nm));
        if pyVal ~= logical(checks.(nm))
            checksMatch = false;
            mismatchedChecks{end+1} = nm; %#ok<AGROW>
        end
    end
    calcStatus = 'PASS';
    if ~all(cellfun(@(f) logical(checks.(f)), checkNames))
        calcStatus = 'FAIL';
    end

    cr = struct();
    cr.scenario = caseName;
    cr.rows = n;
    cr.dt_h = dt_h;
    cr.signal_max_abs_error = sigMax;
    cr.physical_power_balance_max_abs_kw = max(abs(balance));
    cr.metrics_max_abs_error = maxAbs;
    cr.metrics_max_normalized_error = maxNorm;
    cr.electrical_screening_max_abs_error = maxElecDiff;
    cr.checks_match_python = checksMatch;
    cr.mismatched_checks = mismatchedChecks;
    cr.status_python = char(pySum.status);
    cr.status_matlab = calcStatus;
    cr.all_checks_pass = strcmp(calcStatus, 'PASS');
    cr.metrics_comparison = comp;
    caseResults{c} = cr;

    % --- Cross-platform comparison in MATLAB (Python vs Simulink) ---
    sl = readtable(fullfile(root, 'results', 'acceptance', 'simulink', [caseName '_timeseries.csv']), ...
        'VariableNamingRule', 'preserve');
    crs = struct();
    crs.scenario = caseName;
    crs.rows_python = height(py);
    crs.rows_simulink = height(sl);
    rowSignal = struct();
    maxCross = 0; maxSimulinkLocal = 0;
    for i = 1:numel(signals25)
        s = signals25{i};
        d = max(abs(double(py.(s)) - double(sl.(s))));
        rowSignal.(s) = d;
        maxCross = max(maxCross, d);
    end
    crs.signal_max_abs_difference = rowSignal;
    crs.maximum_absolute_difference = maxCross;
    crs.tolerance = crossSummary.tolerance;
    crs.pass = maxCross <= crossSummary.tolerance;
    % Compare with Python compare_platforms output
    pyCross = NaN;
    for k = 1:numel(crossSummary.comparisons)
        if strcmp(crossSummary.comparisons(k).scenario, caseName)
            pyCross = crossSummary.comparisons(k).maximum_absolute_difference;
        end
    end
    crs.python_cross_platform_max = pyCross;
    crs.cross_platform_recompute_error = abs(maxCross - pyCross);
    crossResults{c} = crs;
    crossSignals{c} = rowSignal; %#ok<AGROW>
    crossMax(c) = maxCross; %#ok<AGROW>
end
caseResults = cell2mat(caseResults);
crossResults = cell2mat(crossResults);
verification.case_results = caseResults;
verification.cross_platform = crossResults;

%% 4. Figures ---------------------------------------------------------------
figFiles = {};

% Figure 1: re-computation consistency
fig = figure('Visible', 'off', 'Position', [100 100 1180 520], 'Color', 'w');
subplot(1, 2, 1); hold on; grid on; box on;
sigErr = arrayfun(@(x) max(cell2mat(struct2cell(x.signal_max_abs_error))), caseResults);
metricErr = arrayfun(@(x) x.metrics_max_normalized_error, caseResults);
vals = [max(sigErr(:), 1e-16), max(metricErr(:), 1e-16)];
b = bar(1:numel(cases), vals, 'grouped');
b(1).FaceColor = [0.09 0.21 0.36]; b(2).FaceColor = [0.08 0.54 0.54];
set(gca, 'YScale', 'log', 'XTick', 1:numel(cases), ...
    'XTickLabel', {'夏季晴天', '夏季多云', '冬季阵风', '过渡季', '极端切出', '年度8760'});
ylabel('最大误差（对数坐标）'); ylim([1e-17 1e-4]);
yline(1e-6, '--', 'Color', [0.75 0.22 0.17], 'LineWidth', 1.0);
text(0.55, 2.2e-6, '容差 10^{-6}', 'Color', [0.75 0.22 0.17], 'FontSize', 7);
legend({'公式/状态重算最大绝对误差', '指标复算最大归一化误差'}, 'Location', 'northwest', 'FontSize', 7);
title('(a) MATLAB重算与Python结果一致性');
for i = 1:numel(cases)
    for j = 1:2
        text(i + (j - 1.5) * 0.22, vals(i, j) * 2.2, sprintf('%.1e', vals(i, j)), ...
            'HorizontalAlignment', 'center', 'FontSize', 6.5);
    end
end
subplot(1, 2, 2); hold on; grid on; box on;
cpErr = crossMax; cpErr(cpErr == 0) = 1e-16;
bar(1:numel(cases), cpErr, 0.6, 'FaceColor', [0.18 0.49 0.72]);
set(gca, 'YScale', 'log', 'XTick', 1:numel(cases), ...
    'XTickLabel', {'夏季晴天', '夏季多云', '冬季阵风', '过渡季', '极端切出', '年度8760'});
ylabel('25信号最大绝对差（对数坐标）'); ylim([1e-17 1e-4]);
yline(1e-6, '--', 'Color', [0.75 0.22 0.17], 'LineWidth', 1.0);
text(0.55, 2.2e-6, '容差 10^{-6}', 'Color', [0.75 0.22 0.17], 'FontSize', 7);
legend({'Simulink vs Python（MATLAB重算）'}, 'Location', 'northwest', 'FontSize', 7);
title('(b) 跨平台逐点最大绝对差');
for i = 1:numel(cases)
    text(i, cpErr(i) * 2.2, sprintf('%.2e', cpErr(i)), 'HorizontalAlignment', 'center', 'FontSize', 7);
end
sgtitle('MATLAB独立复核一致性摘要', 'FontWeight', 'bold');
exportgraphics(fig, fullfile(figDir, 'fig_matlab_verification_consistency.png'), 'Resolution', 200);
close(fig);
figFiles{end+1} = 'figures/matlab_verification/fig_matlab_verification_consistency.png';

% Figure 2: annual monthly energy & water from MATLAB re-aggregation
ann = readtable(fullfile(root, 'results', 'acceptance', 'python', 'annual_8760_timeseries.csv'), ...
    'VariableNamingRule', 'preserve');
annTime = datetime(2025, 1, 1) + seconds(double(ann.time_s));
months = month(annTime);
monthlyGrid = accumarray(months, double(ann.p_grid_kw) * 1 / 1000, [12 1]);
monthlyRo = accumarray(months, double(ann.p_ro_kw) * 1 / 1000, [12 1]);
monthlyCurt = accumarray(months, (double(ann.p_curtail_kw) + double(ann.p_export_curtail_kw)) / 1000, [12 1]);
monthlyWater = accumarray(months, double(ann.permeate_m3_h) / 1000, [12 1]);
monthlyShare = monthlyGrid ./ monthlyRo * 100;
fig = figure('Visible', 'off', 'Position', [100 100 1180 680], 'Color', 'w');
subplot(2, 1, 1);
b = bar(1:12, [monthlyRo, monthlyGrid, monthlyCurt], 'grouped');
b(1).FaceColor = [0.15 0.55 0.37]; b(2).FaceColor = [0.53 0.53 0.53]; b(3).FaceColor = [0.99 0.68 0.38];
grid on; box on; xlim([0.4 12.6]); set(gca, 'XTick', 1:12, 'XTickLabel', {});
ylabel('月能量 / MWh');
legend({'RO耗电', '备用电网', '总弃电（含并网上限）'}, 'Location', 'northwest', 'Orientation', 'horizontal');
title('(a) 月度能量平衡（MATLAB由8760小时时序重算）');
subplot(2, 1, 2);
yyaxis left;
bar(1:12, monthlyWater, 0.55, 'FaceColor', [0.45 0.72 0.80]);
ylabel('月产水量 / 10^3 m^3'); ylim([0 100]); grid on; box on;
yyaxis right;
plot(1:12, monthlyShare, '-o', 'Color', [0.75 0.22 0.17], 'LineWidth', 1.3, 'MarkerSize', 3.5);
ylabel('备用电网占RO耗电比例 / %'); ylim([0 35]);
xlim([0.4 12.6]); set(gca, 'XTick', 1:12); xlabel('月份');
legend({'月产水量', '备用电网占比'}, 'Location', 'northwest', 'Orientation', 'horizontal');
title('(b) 月度产水量与备用电网占比');
sgtitle('8760小时年度运行结果（MATLAB复核重算）', 'FontWeight', 'bold');
exportgraphics(fig, fullfile(figDir, 'fig_matlab_annual_monthly.png'), 'Resolution', 200);
close(fig);
figFiles{end+1} = 'figures/matlab_verification/fig_matlab_annual_monthly.png';

% Figure 3: baseline vs optimized RO power for two representative scenarios
fig = figure('Visible', 'off', 'Position', [100 100 1180 720], 'Color', 'w');
plotCases = {'summer_cloudy', 'transition_variable'};
titles = {'(a) 夏季多云：基准直接跟随 vs 优化调度', '(b) 过渡季高波动：基准直接跟随 vs 优化调度'};
for p = 1:2
    subplot(2, 1, p); hold on; grid on; box on;
    d = readtable(fullfile(root, 'results', 'acceptance', 'python', [plotCases{p} '_timeseries.csv']), ...
        'VariableNamingRule', 'preserve');
    th = double(d.time_s) / 3600;
    h1 = plot(th, double(d.p_ro_baseline_kw), '--', 'Color', [0.55 0.55 0.55], 'LineWidth', 1.2);
    h2 = plot(th, double(d.p_re_available_kw), '-', 'Color', [0.45 0.72 0.80], 'LineWidth', 0.9);
    h3 = plot(th, double(d.p_ro_kw), '-', 'Color', [0.09 0.21 0.36], 'LineWidth', 1.9);
    xlim([0 24]); ylim([0 490]);
    ylabel('功率 / kW');
    title(titles{p});
    if p == 1
        legend([h1 h2 h3], {'基准RO（直接跟随）', '可用新能源', '优化RO'}, ...
            'Location', 'southoutside', 'Orientation', 'horizontal', 'FontSize', 7);
    else
        xlabel('时间 / h');
    end
    cvb = cvFn(baseRoOf(d)); cvo = cvFn(double(d.p_ro_kw));
    rmb = rmsFn(double(d.p_ro_baseline_kw)); rmo = rmsFn(double(d.p_ro_kw));
    text(0.3, 458, sprintf('CV: %.4f -> %.4f（抑制率 %.1f%%）；爬坡RMS: %.1f -> %.1f kW（抑制率 %.1f%%）', ...
        cvb, cvo, (cvb - cvo) / cvb * 100, rmb, rmo, (rmb - rmo) / rmb * 100), ...
        'FontSize', 7.2, 'BackgroundColor', [1 1 1 0.85], 'EdgeColor', [0.7 0.7 0.7], 'Margin', 2);
end
sgtitle('优化调度与直接跟随基准仿真验算对比（MATLAB重算）', 'FontWeight', 'bold');
exportgraphics(fig, fullfile(figDir, 'fig_matlab_dispatch_comparison.png'), 'Resolution', 200);
close(fig);
figFiles{end+1} = 'figures/matlab_verification/fig_matlab_dispatch_comparison.png';

% Figure 4: cross-platform error heatmap 6 x 25
matErr = zeros(numel(cases), numel(signals25));
for c = 1:numel(cases)
    for s = 1:numel(signals25)
        nm = signals25{s};
        matErr(c, s) = max(crossSignals{c}.(nm), 1e-16);
    end
end
fig = figure('Visible', 'off', 'Position', [100 100 1320 600], 'Color', 'w');
subplot(1, 3, 1:2);
imagesc(log10(matErr), [-16 -6]);
colormap(parula); cb = colorbar; cb.Label.String = 'log_{10}(最大绝对差)';
set(gca, 'XTick', 1:numel(signals25), 'XTickLabel', signals25, 'XTickLabelRotation', 55, 'FontSize', 6);
set(gca, 'YTick', 1:numel(cases), 'YTickLabel', {'夏季晴天', '夏季多云', '冬季阵风', '过渡季', '极端切出', '年度8760'});
title('(a) MATLAB重算：Python与Simulink逐信号最大绝对差');
subplot(1, 3, 3); hold on; grid on; box on;
bar(1:numel(cases), cpErr, 0.55, 'FaceColor', [0.09 0.21 0.36]);
set(gca, 'YScale', 'log', 'XTick', 1:numel(cases), ...
    'XTickLabel', {'夏晴', '夏云', '冬风', '过渡', '切出', '年度'});
ylabel('最大绝对差（对数坐标）'); ylim([1e-17 1e-4]);
yline(1e-6, '--', 'Color', [0.75 0.22 0.17], 'LineWidth', 1.1);
text(0.1, 2.5e-6, '容差 10^{-6}', 'Color', [0.75 0.22 0.17], 'FontSize', 7);
title('(b) 各工况最大误差');
for i = 1:numel(cases)
    text(i, cpErr(i) * 2.4, sprintf('%.1e', cpErr(i)), 'HorizontalAlignment', 'center', 'FontSize', 6.5);
end
sgtitle('跨平台验证误差汇总（MATLAB直接读取双平台保存结果）', 'FontWeight', 'bold');
exportgraphics(fig, fullfile(figDir, 'fig_matlab_cross_platform_error.png'), 'Resolution', 200);
close(fig);
figFiles{end+1} = 'figures/matlab_verification/fig_matlab_cross_platform_error.png';

verification.figures = figFiles;
verification.monthly_annual = struct('month', num2cell((1:12)'), 'ro_mwh', num2cell(monthlyRo), ...
    'grid_mwh', num2cell(monthlyGrid), 'curtailment_mwh', num2cell(monthlyCurt), ...
    'water_1e3_m3', num2cell(monthlyWater), 'grid_share_pct', num2cell(monthlyShare));

%% 5. Summary and JSON write ------------------------------------------------
allParamPass = all([paramAudit.pass]) && all([derivedAudit.pass]);
allCasePass = all(arrayfun(@(x) x.checks_match_python && x.all_checks_pass && ...
    x.metrics_max_normalized_error < 1e-6 && ...
    max(cell2mat(struct2cell(x.signal_max_abs_error))) < 1e-6, caseResults));
allCrossPass = all([crossResults.pass]);
verification.parameter_audit = paramAudit;
verification.derived_audit = derivedAudit;
verification.parameter_audit_pass = allParamPass;
verification.data_manifest = dataHash;
verification.data_manifest_pass = all([dataHash.match]);
verification.config_sha256_raw = configRawSha;
crossMatrixMax = max(crossMax);
verification.cross_platform_max_abs_difference = crossMatrixMax;
verification.cross_platform_tolerance = crossSummary.tolerance;
verification.cross_platform_pass = allCrossPass;
verification.overall_status = 'PASS';
if ~(allParamPass && allCasePass && allCrossPass && all([dataHash.match]))
    verification.overall_status = 'FAIL';
end
if isfile(fullfile(root, 'simulink_model', 'NE_SWRO_Acceptance.slx'))
    verification.simulink_model_sha256 = sha256_file(fullfile(root, 'simulink_model', 'NE_SWRO_Acceptance.slx'));
    try
        load_system(fullfile(root, 'simulink_model', 'NE_SWRO_Acceptance.slx'));
        blocks = find_system('NE_SWRO_Acceptance', 'SearchDepth', 1, 'Type', 'Block');
        verification.simulink_top_level_blocks = numel(blocks);
        close_system('NE_SWRO_Acceptance', 0);
    catch
        verification.simulink_top_level_blocks = NaN;
    end
end

jsonPath = fullfile(outDir, 'matlab_verification_summary.json');
fid = fopen(jsonPath, 'w');
fwrite(fid, jsonencode(verification, 'PrettyPrint', true), 'char');
fclose(fid);

% Console summary
fprintf('\n===== MATLAB verification summary =====\n');
fprintf('MATLAB: %s\n', version);
fprintf('Parameter audit: %d/%d pass, derived checks: %d/%d pass\n', ...
    sum([paramAudit.pass]), numel(paramAudit), sum([derivedAudit.pass]), numel(derivedAudit));
fprintf('Data manifest: %d/%d match, raw config sha256=%s\n', sum([dataHash.match]), numel(dataHash), configRawSha);
for c = 1:numel(cases)
    x = caseResults(c);
    fprintf('%-20s maxSig=%.3e maxMetricNorm=%.3e checksMatch=%d status(MATLAB/Python)=%s/%s maxCross=%.3e\n', ...
        x.scenario, max(cell2mat(struct2cell(x.signal_max_abs_error))), ...
        x.metrics_max_normalized_error, x.checks_match_python, x.status_matlab, x.status_python, cpErr(c));
end
fprintf('Overall MATLAB verification status: %s\n', verification.overall_status);
fprintf('Summary JSON: %s\n', jsonPath);
end

%% Local helper functions ---------------------------------------------------
function h = sha256_file(path)
fid = fopen(path, 'r');
bytes = fread(fid, Inf, '*uint8');
fclose(fid);
md = java.security.MessageDigest.getInstance('SHA-256');
digest = typecast(md.digest(int8(bytes)), 'uint8');
h = lower(reshape(dec2hex(digest, 2)', 1, []));
end

function x = baseRoOf(t)
x = double(t.p_ro_baseline_kw);
end
