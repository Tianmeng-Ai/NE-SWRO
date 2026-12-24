function render_acceptance_scripts()
% Render MATLAB Function scripts from templates with values read from system_config.json.
% Single source of truth: edit config/system_config.json or the templates, then rerun.

thisDir = fileparts(mfilename('fullpath'));
cfgPath = fullfile(fileparts(thisDir), 'config', 'system_config.json');
cfg = jsondecode(fileread(cfgPath));
pv = cfg.pv;
wind = cfg.wind;
bat = cfg.battery;
ro = cfg.ro;
tank = cfg.water_tank;
grid = cfg.grid_backup;
weights = cfg.controller.weights;

pvTokens = {
    '{{PV_CAPACITY_KW}}', num(pv.capacity_kw);
    '{{PV_G_STC}}', num(pv.g_stc_w_m2);
    '{{PV_T_STC}}', num(pv.t_stc_c);
    '{{PV_NOCT}}', num(pv.noct_c);
    '{{PV_TEMP_COEFF}}', num(pv.temp_coeff_per_c);
    '{{PV_DC_EFF}}', num(pv.dc_system_efficiency);
    '{{PV_INV_RATED}}', num(pv.inverter_rated_kw);
    '{{PV_INV_ETA_RATED}}', num(pv.inverter_efficiency_rated);
    '{{PV_INV_LOSS_COEFF}}', num(pv.inverter_light_load_loss_coeff);
    '{{PV_INV_ETA_MIN}}', num(pv.inverter_min_efficiency);
    '{{PV_MPPT_EFF}}', num(pv.mppt_efficiency);
    '{{PV_AVAIL}}', num(pv.availability)
};
windTokens = {
    '{{WIND_CAPACITY_KW}}', num(wind.capacity_kw);
    '{{WIND_CUT_IN}}', num(wind.cut_in_m_s);
    '{{WIND_RATED}}', num(wind.rated_m_s);
    '{{WIND_CUT_OUT}}', num(wind.cut_out_m_s);
    '{{WIND_HUB_HEIGHT}}', num(wind.hub_height_m);
    '{{WIND_REF_HEIGHT}}', num(wind.reference_height_m);
    '{{WIND_SHEAR}}', num(wind.shear_exponent);
    '{{WIND_STD_DENSITY}}', num(wind.standard_air_density_kg_m3);
    '{{WIND_AIR_PRESSURE}}', num(wind.air_pressure_pa);
    '{{WIND_GAS_CONSTANT}}', num(wind.gas_constant_dry_air);
    '{{WIND_AVAIL}}', num(wind.availability)
};
controllerTokens = {
    '{{BAT_CAPACITY_KWH}}', num(bat.capacity_kwh);
    '{{BAT_MAX_POWER_KW}}', num(bat.max_power_kw);
    '{{BAT_SOC_MIN}}', num(bat.soc_min);
    '{{BAT_SOC_MAX}}', num(bat.soc_max);
    '{{BAT_SOC_NOMINAL}}', num(bat.soc_nominal_target);
    '{{BAT_ETA_CHARGE}}', num(bat.charge_efficiency);
    '{{BAT_ETA_DISCHARGE}}', num(bat.discharge_efficiency);
    '{{BAT_SELF_DISCHARGE}}', num(bat.self_discharge_rate_per_h);
    '{{BAT_AUX_KW}}', num(bat.pcs_auxiliary_kw);
    '{{BAT_DEG_PER_EFC}}', num(bat.degradation_per_efc);
    '{{BAT_SOH_FLOOR}}', num(bat.degradation_floor_soh);
    '{{RO_DESIGN_POWER}}', num(ro.design_power_kw);
    '{{RO_MIN_POWER}}', num(ro.min_power_kw);
    '{{RO_MAX_POWER}}', num(ro.max_power_kw);
    '{{RO_RAMP_LIMIT}}', num(ro.ramp_limit_kw_per_h);
    '{{RO_DESIGN_PERMEATE}}', num(ro.design_permeate_m3_h);
    '{{RO_DESIGN_PRESSURE}}', num(ro.design_pressure_bar);
    '{{RO_DESIGN_RECOVERY}}', num(ro.design_recovery);
    '{{RO_TDS_LIMIT}}', num(ro.permeate_tds_limit_mg_l);
    '{{TANK_CAPACITY}}', num(tank.capacity_m3);
    '{{TANK_RESERVE}}', num(tank.reserve_min_m3);
    '{{TANK_TARGET}}', num(tank.target_m3);
    '{{GRID_MAX_POWER}}', num(grid.max_power_kw);
    '{{FORECAST_ALPHA}}', num(cfg.controller.forecast_alpha);
    '{{W_GRID}}', num(weights.grid);
    '{{W_STABILITY}}', num(weights.stability);
    '{{W_CURTAIL}}', num(weights.curtailment);
    '{{W_BATTERY}}', num(weights.battery);
    '{{W_MEMBRANE}}', num(weights.membrane);
    '{{W_TANK}}', num(weights.tank);
    '{{W_SEC}}', num(weights.sec)
};

render_one(fullfile(thisDir, 'templates', 'pv_acceptance.m.tpl'), ...
    fullfile(thisDir, 'pv_acceptance.m'), pvTokens);
render_one(fullfile(thisDir, 'templates', 'wind_acceptance.m.tpl'), ...
    fullfile(thisDir, 'wind_acceptance.m'), windTokens);
render_one(fullfile(thisDir, 'templates', 'controller_ro_acceptance.m.tpl'), ...
    fullfile(thisDir, 'controller_ro_acceptance.m'), controllerTokens);
fprintf('Rendered acceptance MATLAB Function scripts from config/system_config.json\n');
end

function value = num(x)
value = sprintf('%.17g', double(x));
end

function render_one(templatePath, outputPath, tokens)
text = fileread(templatePath);
for i = 1:size(tokens, 1)
    text = strrep(text, tokens{i, 1}, tokens{i, 2});
end
fid = fopen(outputPath, 'w');
if fid < 0
    error('Cannot write %s', outputPath);
end
fwrite(fid, text);
fclose(fid);
end
