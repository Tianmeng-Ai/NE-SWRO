function P_wind = WindPowerFcn(v)
%WindPowerFcn  风力发电功率特性曲线 (Simulink MATLAB Function)
%   输入: v — 轮毂高度风速 (m/s)
%   输出: P_wind — 风电场总输出功率 (kW)

% 风机参数
P_rated   = 2000;   % 单机额定功率 (kW)
n_turb    = 3;      % 台数
v_in      = 3;      % 切入风速 (m/s)
v_rated   = 12;     % 额定风速 (m/s)
v_out     = 25;     % 切出风速 (m/s)
eta_total = 0.97 * 0.96 * 0.95;  % 综合效率

if v < v_in
    P = 0;
elseif v < v_rated
    P = P_rated * (v^3 - v_in^3) / (v_rated^3 - v_in^3);
elseif v <= v_out
    P = P_rated;
else
    P = 0;
end

P_wind = P * n_turb * eta_total;
end
