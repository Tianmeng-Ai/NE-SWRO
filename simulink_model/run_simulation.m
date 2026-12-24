%% run_simulation.m — 运行 Simulink 仿真并生成结果图

modelName = 'NE_SWRO_System';

if ~bdIsLoaded(modelName)
    try load_system(modelName);
    catch, error('请先运行 build_model_v2.m'); end
end

%% 运行仿真
fprintf('\n=== 开始 Simulink 仿真 ===\n');
tic;
simOut = sim(modelName);
elapsed = toc;
fprintf('仿真完成! 耗时: %.1f s\n', elapsed);

%% 提取结果 (To Workspace 块输出的 timeseries 到基础工作区)
% sim() 返回的 simOut 中包含 To Workspace 的变量
vars = {'sim_P_pv','sim_P_wind','sim_P_re','sim_P_ro', ...
        'sim_Q_permeate','sim_SEC','sim_P_bess','sim_SOC'};

for i = 1:length(vars)
    vname = vars{i};
    if isprop(simOut, vname)
        val = simOut.(vname);
        if isa(val, 'timeseries')
            assignin('base', vname, val);
        end
    elseif evalin('base', sprintf('exist(''%s'',''var'')', vname))
        % 已在基础工作区
    end
end

% 从基础工作区读取
try
    P_pv       = evalin('base', 'sim_P_pv.Data');
    P_wind     = evalin('base', 'sim_P_wind.Data');
    P_re       = evalin('base', 'sim_P_re.Data');
    P_ro       = evalin('base', 'sim_P_ro.Data');
    Q_permeate = evalin('base', 'sim_Q_permeate.Data');
    SEC        = evalin('base', 'sim_SEC.Data');
    P_bess     = evalin('base', 'sim_P_bess.Data');
    SOC        = evalin('base', 'sim_SOC.Data');
catch
    % 备选: 直接从 simOut 获取
    try
        P_pv       = simOut.get('sim_P_pv').Data;
        P_wind     = simOut.get('sim_P_wind').Data;
        P_re       = simOut.get('sim_P_re').Data;
        P_ro       = simOut.get('sim_P_ro').Data;
        Q_permeate = simOut.get('sim_Q_permeate').Data;
        SEC        = simOut.get('sim_SEC').Data;
        P_bess     = simOut.get('sim_P_bess').Data;
        SOC        = simOut.get('sim_SOC').Data';
    catch ME2
        fprintf('数据提取失败: %s\n', ME2.message);
        fprintf('请在Simulink中手动运行后查看工作区变量\n');
        return;
    end
end

n = length(P_pv);
t_h = (0:n-1)' / 3600;

fprintf('\n=== 仿真结果 ===\n');
fprintf('数据点数: %d\n', n);
fprintf('新能源均值: %.0f kW, 峰值: %.0f kW\n', mean(P_re), max(P_re));
ro_active = P_ro(P_ro > 0);
if ~isempty(ro_active)
    fprintf('海淡均值: %.0f kW, 运行 %.1f h\n', mean(ro_active), length(ro_active)/3600);
    fprintf('平均比能耗: %.2f kWh/m³\n', mean(SEC(SEC > 0)));
end
fprintf('SOC: %.3f ~ %.3f (终值 %.3f)\n', min(SOC), max(SOC), SOC(end));

% 功率波动抑制率
cv_re = std(P_re) / max(mean(P_re), 1);
cv_ro = std(ro_active) / max(mean(ro_active), 1);
suppression = max(0, (cv_re - cv_ro) / max(cv_re, 0.001) * 100);
fprintf('>>> 功率波动抑制率: %.2f%% <<<\n', suppression);

%% 生成图表
fig_dir = fullfile(fileparts(mfilename('fullpath')), '..', 'figures');
if ~exist(fig_dir, 'dir'), mkdir(fig_dir); end

% 图9: Simulink仿真总览
figure('Position', [100 100 1400 900], 'Visible', 'off');

subplot(4,1,1);
area(t_h, P_pv, 'FaceColor', [1 .55 0], 'FaceAlpha', .4, 'EdgeColor', 'none'); hold on;
area(t_h, P_wind, 'FaceColor', [.25 .41 .88], 'FaceAlpha', .4, 'EdgeColor', 'none');
yline(1500, 'r--', 'LineWidth', 1.2);
ylabel('新能源出力 (kW)'); legend('光伏','风电','设计功率','Location','ne');
title('Simulink 仿真 — 新能源耦合海水淡化系统 (夏季晴天)'); grid on; xlim([0 24]);

subplot(4,1,2);
plot(t_h, P_ro, 'Color', [.18 .55 .34], 'LineWidth', 1.2);
yline(1500, 'r--'); yline(300, '--', 'Color', [1 .65 0]);
ylabel('海淡功率 (kW)'); legend('实际功率','设计功率','最低功率','Location','ne'); grid on; xlim([0 24]);

subplot(4,1,3);
plot(t_h, Q_permeate, 'b', 'LineWidth', 1.2);
ylabel('产水量 (m³/h)'); grid on; xlim([0 24]);

subplot(4,1,4);
yyaxis left; plot(t_h, SOC, 'Color', [.55 0 .55], 'LineWidth', 1.2); ylabel('SOC'); ylim([0 1]);
yyaxis right; plot(t_h, P_bess, 'Color', [.86 .08 .24], 'LineWidth', .8); ylabel('储能功率 (kW)');
xlabel('时间 (h)'); grid on; xlim([0 24]); legend('SOC','储能功率','Location','ne');

saveas(gcf, fullfile(fig_dir, 'fig09_simulink_overview.png'));
fprintf('✓ fig09_simulink_overview.png\n');

% 图10: 功率平衡
figure('Position', [100 100 1200 500], 'Visible', 'off');
plot(t_h, P_re, 'Color', [.2 .6 .2], 'LineWidth', .8); hold on;
plot(t_h, P_ro, 'Color', [.86 .08 .24], 'LineWidth', 1.2);
plot(t_h, P_bess, 'Color', [.25 .41 .88], 'LineWidth', .8);
yline(0, 'k-');
xlabel('时间 (h)'); ylabel('功率 (kW)');
title('Simulink 仿真 — 功率平衡'); legend('新能源','海淡','储能','Location','ne'); grid on; xlim([0 24]);
saveas(gcf, fullfile(fig_dir, 'fig10_simulink_power_balance.png'));
fprintf('✓ fig10_simulink_power_balance.png\n');

%% 保存数据
results_dir = fullfile(fileparts(mfilename('fullpath')), '..', 'results');
if ~exist(results_dir, 'dir'), mkdir(results_dir); end
save(fullfile(results_dir, 'simulink_results.mat'), 'P_pv','P_wind','P_re','P_ro', ...
    'Q_permeate','SEC','P_bess','SOC','suppression','elapsed');
fprintf('✓ simulink_results.mat\n');

fprintf('\n=== Simulink 仿真完成 ===\n');
