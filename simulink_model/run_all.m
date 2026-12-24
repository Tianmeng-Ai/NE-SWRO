%% run_all.m — 一键运行全部
fprintf('============================================\n');
fprintf(' 新能源耦合海水淡化 Simulink 仿真系统\n');
fprintf('============================================\n\n');

try
    fprintf('[1/3] 初始化参数...\n');
    init_params;
    
    fprintf('\n[2/3] 搭建Simulink模型...\n');
    build_model_v2;
    
    fprintf('\n[3/3] 运行仿真...\n');
    run_simulation;
    
catch e
    fprintf('\n=== 错误 ===\n');
    fprintf('位置: %s (第%d行)\n', e.stack(1).name, e.stack(1).line);
    fprintf('信息: %s\n', e.message);
    for j = 2:min(3, length(e.stack))
        fprintf('  调用: %s (第%d行)\n', e.stack(j).name, e.stack(j).line);
    end
end

fprintf('\n============================================\n');
fprintf(' 完成\n');
fprintf('============================================\n');
