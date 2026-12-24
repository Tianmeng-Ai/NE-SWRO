cd('/Users/wyz/Library/CloudStorage/OneDrive-个人/Documents/工作/科研/海水淡化科研/电气部分/新能源耦合海水处理仿真/simulink_model');
init_params;
build_model_v2;

fprintf('尝试运行仿真...\n');
try
    simOut = sim('NE_SWRO_System', 'StopTime', '3600');  % 先测试1小时
    fprintf('仿真成功!\n');
    % 检查输出
    whos('-file', '');
catch e
    fprintf('失败: %s (行%d)\n', e.message, e.stack(1).line);
    
    % 尝试不同方式
    try
        set_param('NE_SWRO_System', 'StopTime', '3600');
        sim('NE_SWRO_System');
        fprintf('第二次尝试成功!\n');
    catch e2
        fprintf('第二次也失败: %s\n', e2.message);
    end
end
exit
