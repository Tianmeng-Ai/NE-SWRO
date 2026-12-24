function meta = init_acceptance(scenario_name)
% Load one acceptance CSV, validate it, read system_config.json and publish deterministic inputs.

if nargin < 1
    scenario_name = 'summer_cloudy';
end
this_dir = fileparts(mfilename('fullpath'));
project_dir = fileparts(this_dir);
config_path = fullfile(project_dir, 'config', 'system_config.json');
cfg = jsondecode(fileread(config_path));
csv_path = fullfile(project_dir, 'data', 'acceptance', [scenario_name '.csv']);
if ~isfile(csv_path)
    error('Acceptance input not found: %s', csv_path);
end

required = {'time_s', 'irradiance_w_m2', 'ambient_temp_c', 'wind_speed_m_s', ...
    'feed_temp_c', 'feed_tds_mg_l', 'water_demand_m3_h'};
data = readtable(csv_path, 'VariableNamingRule', 'preserve');
for i = 1:numel(required)
    if ~ismember(required{i}, data.Properties.VariableNames)
        error('Acceptance input missing column %s: %s', required{i}, csv_path);
    end
end
t = double(data.time_s);
dt = diff(t);
if numel(t) < 2 || any(dt <= 0)
    error('Acceptance input time_s must be strictly increasing: %s', csv_path);
end
if max(abs(dt - median(dt))) > 1e-6 * max(median(dt), 1.0)
    error('Acceptance input time step is not uniform: %s', csv_path);
end
for i = 1:numel(required)
    if any(~isfinite(double(data.(required{i}))))
        error('Acceptance input contains non-finite values in %s: %s', required{i}, csv_path);
    end
end

step_s = median(dt);
dt_h = step_s / 3600.0;

ts_irradiance = timeseries(data.irradiance_w_m2, t);
ts_ambient_temp = timeseries(data.ambient_temp_c, t);
ts_wind_speed = timeseries(data.wind_speed_m_s, t);
ts_feed_temp = timeseries(data.feed_temp_c, t);
ts_feed_tds = timeseries(data.feed_tds_mg_l, t);
ts_water_demand = timeseries(data.water_demand_m3_h, t);

assignin('base', 'ts_irradiance', ts_irradiance);
assignin('base', 'ts_ambient_temp', ts_ambient_temp);
assignin('base', 'ts_wind_speed', ts_wind_speed);
assignin('base', 'ts_feed_temp', ts_feed_temp);
assignin('base', 'ts_feed_tds', ts_feed_tds);
assignin('base', 'ts_water_demand', ts_water_demand);
assignin('base', 'acceptance_stop_time', t(end));
assignin('base', 'acceptance_dt_h', dt_h);
assignin('base', 'pcc_export_limit_kw', cfg.grid_connection.pcc_export_limit_kw);
assignin('base', 'soc_initial', cfg.battery.soc_initial);
assignin('base', 'tank_initial', cfg.water_tank.initial_m3);
assignin('base', 'ro_initial', cfg.ro.design_power_kw);
assignin('base', 'forecast_initial', 0.0);
if cfg.battery.degradation_per_efc > 0 && cfg.battery.soh_initial < 1.0
    efc0 = (1.0 - cfg.battery.soh_initial) / cfg.battery.degradation_per_efc;
    throughput_initial = efc0 * 2.0 * cfg.battery.capacity_kwh;
else
    throughput_initial = 0.0;
end
assignin('base', 'throughput_initial', throughput_initial);

meta = struct('scenario', scenario_name, 'input_path', csv_path, ...
    'n_points', height(data), 'stop_time_s', t(end), ...
    'step_s', step_s, 'dt_h', dt_h, ...
    'algorithm_version', cfg.algorithm_version);
end
