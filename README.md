# 新能源耦合海水处理仿真工程（验收完善版）

## 1. 整体模型概述

本工程研究“光伏 + 风电 + 储能（BESS）+ 备用配电网”耦合反渗透海水淡化（SWRO）的逐时功率调度，算法版本 `acceptance-3.0.0`，全部参数单一来源于 `config/system_config.json`。

同一套模型方程有三套相互独立的实现并互为验证：

| 实现 | 位置 | 角色 |
|---|---|---|
| Python 参考实现与验收 | `acceptance/`（入口 `run_python_acceptance.py`、`run_extended_acceptance.py` 等） | 生成工况输入、计算基准/优化结果与 28 项验收指标 |
| Simulink 验收模型 | `simulink_model/NE_SWRO_Acceptance.slx` | 与 Python 同式独立实现，定步长离散仿真 |
| MATLAB 独立复算 | `matlab_verification/run_matlab_verification.m` | 不复用模型，按公式重算并比对 Python 摘要与 Simulink 时序 |

**模型主链路（单步长）**：输入辐照度/环境温度/风速/进水温度/进水 TDS/供水需求 → 光伏、风电出力 → 叠加得可用新能源 `p_re_available` → 经 PCC 并网上限（1000 kW，无逆流）截断得并网利用功率 `p_re`，超出部分记为并网弃电 `p_export_curtail` → 调度控制器在 26 个 RO 功率候选（`0` 及 `180–420 kW`，步长 10 kW）中择优：余电给储能充电，不足时储能放电、再由备用电网（≤420 kW）补足，仍不足则母线弃电；RO 产水进入储罐满足供水需求。硬约束含 SOC 0.15–0.90、RO 爬坡 240 kW/h 与启停方式、产水 TDS ≤ 500 mg/L、储罐 ≥ 100 m³、SOH ≥ 0.80 等；目标函数为备用电网、爬坡稳定、弃电、储能、膜启停、储罐水量、SEC 七项加权。

**验收工况**：5 个 24 h 工况（`summer_clear`、`summer_cloudy`、`winter_gusty`、`transition_variable`、`extreme_cutout`，300 s 步长）与 1 个年度工况（`annual_8760`，3600 s 步长）；另有 8 个配比/容量敏感性工况（`mix_pv000/025/040/060/075/100`、`scale_1200`、`scale_1800`，年度 8760 h）。

**本 README 覆盖范围**：工程内全部 49 个 `.m` 与 5 个 `.slx`（无 `.mdl`），见下表；Python、TeX 文件仅在数据流中提及。

| 位置 | `.m` | `.slx` | 定位 |
|---|---:|---:|---|
| `simulink_model/` | 24 | 4 | 验收基线、配比建模脚本、历史版本（2026-05） |
| `matlab_verification/` | 1 | 0 | MATLAB 独立复核 |
| `results/acceptance/capacity_mix/simulink_scripts/<8 个工况>/` | 24 | 0 | 自动生成的配比工况脚本（不是手写源码） |
| `results/acceptance/capacity_mix/simulink_work/` | 0 | 1 | 自动生成的配比模型（运行产物） |
| **合计** | **49** | **5** | |

---

## 2. 主入口与主要数据流

### 2.1 主入口

| 入口（MATLAB 中运行） | 作用 | 主要输出 |
|---|---|---|
| `simulink_model/run_acceptance_scenarios.m` | **验收推荐入口**：渲染脚本 → 重建模型 → 跑 6 个工况 | `results/acceptance/simulink/<工况>_timeseries.csv`、`_results.mat` |
| `simulink_model/build_acceptance_model.m` | 仅重建 `NE_SWRO_Acceptance.slx`（会先删旧模型） | `simulink_model/NE_SWRO_Acceptance.slx` |
| `init_acceptance('summer_clear')` 等 | 单工况交互调试前先把输入发布到 base 工作区，再 `sim('NE_SWRO_Acceptance')` | base 工作区变量 |
| `simulink_model/run_capacity_mix_simulink.m` | 跑 8 个配比/容量工况（不改动基线模型与脚本） | `results/acceptance/capacity_mix/simulink/<工况>_timeseries.csv`、`_results.mat`、`simulink_run_meta.json` |
| `matlab_verification/run_matlab_verification.m` | MATLAB 独立复算与跨平台比对 | `results/acceptance/matlab/matlab_verification_summary.json`、`figures/matlab_verification/*.png` |

Python 侧主入口（承接 Simulink 产物）：`run_python_acceptance.py` → `run_capacity_mix_analysis.py` → `compare_platforms.py` → `finalize_acceptance.py`（固化证据清单与 SHA-256）。

### 2.2 验收基线数据流

```
config/system_config.json ──► render_acceptance_scripts.m ──► templates/*.m.tpl
        │                              │ 替换 {{占位符}}
        │                              ▼
        │                pv_acceptance.m / wind_acceptance.m / controller_ro_acceptance.m
        │                              │ build_acceptance_model.m 将脚本写入 MATLAB Function 块
        ▼                              ▼
data/acceptance/<工况>.csv ──► init_acceptance.m ──► base 工作区 ts_* 与 acceptance_* 参数
        （6 个工况）                                   │
                                                       ▼
                                        NE_SWRO_Acceptance.slx ──sim()──► simOut: 25 个 sim_* 时序
                                                       │ run_acceptance_scenarios.m
                                                       ▼
                       results/acceptance/simulink/<工况>_timeseries.csv（25 列，列名与 Python 一致）
                                                       │
                          ┌────────────────────────────┴────────────────────────────┐
                          ▼                                                         ▼
             compare_platforms.py（Python）                          run_matlab_verification.m（MATLAB）
             results/acceptance/cross_platform_summary.json          results/acceptance/matlab/*.json
```

### 2.3 配比/容量敏感性数据流

```
results/acceptance/capacity_mix/configs/<工况>.json   （仅 pv/wind 容量不同，PCC 上限保持 1000 kW）
        │ render_config_scripts.m
        ▼
capacity_mix/simulink_scripts/<工况>/{pv,wind,controller_ro}_acceptance.m
        │ build_capacity_mix_model.m（拓扑同基线，内嵌上述脚本）
        ▼
capacity_mix/simulink_work/NE_SWRO_CapacityMix.slx （每工况删除重建，仅保留最后一次构建版本）
        │ run_capacity_mix_simulink.m：init_acceptance('annual_8760') 发布输入后 sim()
        ▼
capacity_mix/simulink/<工况>_timeseries.csv、<工况>_results.mat、simulink_run_meta.json
```

### 2.4 历史链路（2026-05，不参与验收）

```
init_params.m ──► build_model_v2.m ──► 注入 {pv,bess,ro,pms}_simfcn.m ──► NE_SWRO_System.slx
                                                                              │ run_simulation.m（或 run_all.m 一键）
                                                                              ▼
                                                     results/simulink_results.mat、figures/fig09/fig10_*.png
build_model.m ──► new_energy_seawater_desalination.slx（工程内不存在，未完成）
NE_SWRO_OpenLoop.slx（内嵌 ro_simfcn.m）、NE_RO_Simple.slx（无脚本）为独立测试模型。
```

---

## 3. 验收基线链路文件（`simulink_model/`）

### 3.1 `render_acceptance_scripts.m`
- **作用**：从 `config/system_config.json` 渲染 3 个 MATLAB Function 源码，保证“配置 → 脚本”单一来源。
- **关键内容**：`render_one` 逐项 `strrep` 占位符后写出；`num` 以 `%.17g` 格式化数值。
- **输入 → 输出**：读取 `config/system_config.json` 与 `templates/{pv,wind,controller_ro}_acceptance.m.tpl` → 覆盖写 `simulink_model/{pv,wind,controller_ro}_acceptance.m`。
- **配置参数**：光伏 12 项、风电 11 项、控制器 31 项（电池、RO、储罐、备用电网、预测系数、7 个权重），取值与作用见 §3.5–3.7。

### 3.2 `init_acceptance.m`
- **作用**：函数 `meta = init_acceptance(scenario_name)`（默认 `summer_cloudy`），读取并校验一个验收工况输入，把所有输入与初始状态发布到 base 工作区。
- **输入**：`data/acceptance/<scenario_name>.csv`（必须含 `time_s, irradiance_w_m2, ambient_temp_c, wind_speed_m_s, feed_temp_c, feed_tds_mg_l, water_demand_m3_h`，时间严格递增、等步长、无 NaN/Inf）。
- **输出**：`ts_irradiance, ts_ambient_temp, ts_wind_speed, ts_feed_temp, ts_feed_tds, ts_water_demand`（`timeseries`）；`acceptance_stop_time`（=末时刻）、`acceptance_dt_h`（步长/3600）、`pcc_export_limit_kw`、`soc_initial`、`tank_initial`、`ro_initial`（= `ro.design_power_kw`）、`forecast_initial`（= 0）、`throughput_initial`（由初始 SOH 反推的等效吞吐量，SOH=1 时为 0）；返回 `meta` 结构体（点数、步长、终止时间、算法版本）。
- **关系**：`run_acceptance_scenarios.m`、`run_capacity_mix_simulink.m` 在每次 `sim` 前调用；也是单工况交互运行的必要前置（否则 From Workspace 变量不存在）。

### 3.3 `build_acceptance_model.m`
- **作用**：脚本，程序化重建验收模型并覆盖保存为 `simulink_model/NE_SWRO_Acceptance.slx`（先调用 `render_acceptance_scripts`，删除旧模型）。
- **关键模块**：6 个 From Workspace；3 个 MATLAB Function 子系统（`PV_Model`、`Wind_Model`、`Controller_RO`，经 `sfroot` 注入 §3.5–3.7 的脚本）；`Renewable_Sum`（++）、`Renewable_Limit`（Saturation 0…`pcc_export_limit_kw`）、`Export_Curtail`（+−）；5 个 Unit Delay（`SOC_State`、`Tank_State`、`RO_Previous`、`Forecast_State`、`Throughput_State`）；常量 `DtH`；25 个 To Workspace。
- **反馈连线**：`Controller_RO/6→SOC_State`、`/7→Tank_State`、`/2→RO_Previous`、`/11→Forecast_State`、`/18→Throughput_State`。
- **求解器设置**：`Fixed-step / FixedStepDiscrete / FixedStep=300 / StopTime='acceptance_stop_time'`，`ReturnWorkspaceOutputs/SaveTime/SaveOutput = on`。
- **输出**：`NE_SWRO_Acceptance.slx`（顶层 43 个模块）；正常运行日志 `Built NE_SWRO_Acceptance.slx`。
- **关系**：被 `run_acceptance_scenarios.m` 首先调用；生成的模型由 `run_matlab_verification.m` 核验哈希与顶层块数。

### 3.4 `run_acceptance_scenarios.m`
- **作用**：验收主运行脚本：`render_acceptance_scripts` → `build_acceptance_model` → 依次运行 6 个工况。
- **流程**：对每个工况 `init_acceptance` → `load_system` → 按 `meta` 设置 `FixedStep`（日 300 s / 年度 3600 s）与 `StopTime` → `sim` → 把 25 个 `sim_*` 时序按 `columns` 列名写入 CSV 并保存 MAT（含 `resultTable`、`meta`）→ 关闭模型。
- **输出**：`results/acceptance/simulink/{summer_clear,summer_cloudy,winter_gusty,transition_variable,extreme_cutout,annual_8760}_timeseries.csv` 与 `_results.mat`。
- **关系**：产物供 `compare_platforms.py`、`generate_extended_report_figures.py`、`generate_simulation_evidence_figures.py`、`run_matlab_verification.m`、`finalize_acceptance.py` 使用；每次运行都会重建（覆盖）基线 `.slx`。

### 3.5 `pv_acceptance.m`
- **作用**：MATLAB Function 源码 `p_pv = pv_acceptance(irradiance, ambient_temp, wind_speed)`，内嵌于 `NE_SWRO_Acceptance.slx` 的 `PV_Model`（由模板生成，勿手改）。
- **公式**：`T_cell = Tamb + (45−20)/800·G·max(1−0.1v, 0.5)`；`P_dc = 600·G/1000·max(0,1−0.0035(T_cell−25))·0.958`；逆变器效率 `η = max(0.90, 0.98 − 0.06(1−P_dc/600)²)`；`P_ac = P_dc·η·0.995`，输出限幅 `[0, 600] kW`。
- **配置参数**：容量 600 kW、`G_stc` 1000、`T_stc` 25 ℃、NOCT 45 ℃、温度系数 −0.0035 /℃、直流效率 0.958、逆变器额定 600 kW / 额定效率 0.98 / 轻载损失系数 0.06 / 最低效率 0.90、MPPT 0.995、可用率 1。
- **输入 → 输出**：3 路气象 `timeseries` → `p_pv`（kW），记入 `sim_p_pv`。

### 3.6 `wind_acceptance.m`
- **作用**：MATLAB Function 源码 `p_wind = wind_acceptance(reference_wind_speed, ambient_temp)`，内嵌于 `Wind_Model`。
- **公式**：轮毂风速 `v_hub = v_ref·(80/10)^0.14`；`v_hub<3` 或 `>25` 输出 0，`3≤v_hub<12` 按 `900·(v³−3³)/(12³−3³)` 三次曲线，`12≤v_hub≤25` 为 900 kW；再乘空气密度比 `ρ/1.225`（`ρ = 101325/(287.05·(T+273.15))`）及可用率，限幅 `[0, 900] kW`。
- **配置参数**：容量 900 kW、切入 3 / 额定 12 / 切出 25 m/s、轮毂高度 80 m、参考高度 10 m、风切变指数 0.14、标准空气密度 1.225 kg/m³、气压 101325 Pa、干空气气体常数 287.05、可用率 1。
- **输入 → 输出**：参考高度风速与环境温度 → `p_wind`（kW），记入 `sim_p_wind`。

### 3.7 `controller_ro_acceptance.m`
- **作用**：核心调度 MATLAB Function，内嵌于 `Controller_RO`。
- **签名**：输入 10 个 `p_re, feed_temp, feed_tds, water_demand, soc, tank, p_previous, forecast_previous, throughput_previous, dt_h`；输出 20 个 `p_base, p_ro, p_bess, p_curtail, p_grid, soc_next, tank_next, q_perm, sec, tds_perm, forecast_next, power_residual, pressure, recovery, objective, water_shortage, soh_next, throughput_next_kwh, p_bess_loss_kw, p_bess_aux_kw`。
- **关键逻辑**：① 基准功率 `p_base = 0`（`p_re` 低于最小功率 180 kW）否则 `min(p_re, 420)`；② 当前 SOH 由累计吞吐量推得、当前可用容量 `E·SOH`；③ EWMA 预测 `forecast_next = 0.65·p_re + 0.35·forecast_prev`，SOC 目标带 `0.55 + 0.16·(360 − forecast)/360` 限幅 `[0.36, 0.76]`；④ 对 26 个候选 `p_ro`（0 与 180–420 kW 步长 10 kW）逐一校验爬坡/启停（`|Δp| ≤ 240·dt_h`，从 0 启动只能取 180 kW）、功率平衡（余电充电受 SOC 上限与 400 kW 限制、缺口由储能放电与备用电网 ≤420 kW 补足、仍缺则判不可行）、RO 变负荷产水与压力、TDS（`≤500 mg/L`）、储罐（`reserve − tank_raw ≤ 0` 即 ≥100 m³）；⑤ 对可行候选按 7 项加权目标取最小：备用电网 3.0、爬坡稳定 1.8、弃电 0.4、储能（功率+SOC 偏差+损耗）0.35、膜启动/爬坡 0.5、储罐（偏差+备用惩罚+溢流）2.5、SEC 0.1；若全部不可行则回退 `p_ro = 360, p_bess = 0, …`。
- **符号约定**：`p_bess > 0` 充电、`< 0` 放电；`p_bess_aux_kw = 2`（储能辅电）；`soc_next/soh_next/throughput_next_kwh` 为下一时刻状态。
- **配置参数**：电池 1200 kWh / 400 kW、SOC 0.15–0.90、目标 0.55、η 充/放 0.95、自放电 1e-4 /h、辅电 2 kW、衰减 2e-5 /EFC、SOH 下限 0.80；RO 设计 360 kW、最小 180、最大 420、爬坡 240 kW/h、设计产水 90 m³/h、设计压力 65 bar、设计回收率 0.45、TDS 上限 500 mg/L；储罐 1000 m³、备用 100、目标 600；备用电网 420 kW；预测系数 0.65 及上述 7 个权重。
- **关系**：由 `render_acceptance_scripts.m` 从模板渲染；被 `build_acceptance_model.m` 注入模型；与 Python `acceptance/model.py` 的 `dispatch_step` 逐式对应。

### 3.8 `NE_SWRO_Acceptance.slx`
- **作用**：验收基线 Simulink 模型（由 §3.3 程序化生成，当前磁盘文件内嵌脚本与 §3.5–3.7 同源，差异见 §7.3）。
- **结构**：顶层 43 个模块 = 6 From Workspace + 3 MATLAB Function 子系统 + 1 Constant（`DtH`）+ 2 Sum + 1 Saturate + 5 Unit Delay + 25 To Workspace；状态由 5 个 Unit Delay 构成一阶滞后闭环，其余为无记忆代数计算。
- **所需 base 工作区变量**：`ts_*` 6 个、`pcc_export_limit_kw`、`soc_initial`、`tank_initial`、`ro_initial`、`forecast_initial`、`throughput_initial`、`acceptance_dt_h`、`acceptance_stop_time`（全部由 `init_acceptance.m` 发布）。
- **配置**：定步长离散求解器，`FixedStep = 300`（运行时按工况改写为 300 或 3600），`StopTime = acceptance_stop_time`，保存时间与输出。
- **输出（25 路 To Workspace → `sim_*`）**：`sim_p_pv, sim_p_wind, sim_p_re_available, sim_p_re, sim_p_export_curtail, sim_p_ro_baseline, sim_p_ro, sim_p_bess, sim_p_curtail, sim_p_grid, sim_soc, sim_tank, sim_q_perm, sim_sec, sim_tds_perm, sim_forecast, sim_power_residual, sim_pressure, sim_recovery, sim_objective, sim_water_shortage, sim_soh, sim_throughput, sim_p_bess_loss, sim_p_bess_aux`。
- **关系**：调用链见 §2.2；哈希纳入证据清单；仅通过 `run_acceptance_scenarios.m`（或先 `init_acceptance` 再 `sim`）运行，直接点 Run 会因缺少工作区变量报错。

---

## 4. 配比/容量敏感性链路（`simulink_model/` 与 `results/.../capacity_mix/`）

### 4.1 `render_config_scripts.m`
- **作用**：函数 `render_config_scripts(cfgPath, outDir)`，与 §3.1 使用同一套占位符映射，但从指定配置渲染到指定目录，**不改动**基线脚本。
- **输入 → 输出**：`configs/<工况>.json` → `outDir/{pv,wind,controller_ro}_acceptance.m`（目录不存在则创建）。

### 4.2 `build_capacity_mix_model.m`
- **作用**：函数 `info = build_capacity_mix_model(modelName, scriptsDir, modelPath)`，按与 §3.3 完全相同的拓扑构建模型，但内嵌 `scriptsDir` 下的脚本并保存到 `modelPath`，避免覆盖基线 `.slx`/`.m`。
- **输出**：生成 `NE_SWRO_CapacityMix.slx`；返回 `info`（模型路径、顶层块数 43、输出路数 25）。
- **配置**：求解器、6 个 `ts_*` 输入、25 路 `sim_*` 输出及全部块参数含义同 §3.3、§3.8；仅 `PV_Model`/`Wind_Model` 内嵌脚本换成 `scriptsDir` 下的版本。

### 4.3 `run_capacity_mix_simulink.m`
- **作用**：脚本，依次仿真 8 个配比/容量工况；每个工况独立渲染、独立建模、独立求解并记录耗时与状态，失败则捕获错误继续下一工况。
- **流程**：`configs/<工况>.json` → `render_config_scripts` → `build_capacity_mix_model`（模型落在 `simulink_work/`，运行时 `cd` 到该目录以隔离缓存）→ `init_acceptance('annual_8760')` → `FixedStep=3600`、`StopTime=meta.stop_time_s` → `sim` → 写 CSV/MAT → 关闭模型。
- **输出**：`capacity_mix/simulink/<工况>_timeseries.csv`、`<工况>_results.mat`、`capacity_mix/simulink_run_meta.json`（各工况 status、行数、耗时、块数、步长、MATLAB 版本等）。
- **关系**：下游由 `run_capacity_mix_analysis.py`、`compare_capacity_mix_simulink.py` 分析并比对。

### 4.4 生成的 24 个按工况脚本（`capacity_mix/simulink_scripts/<工况>/`）
每个目录含 `pv_acceptance.m`、`wind_acceptance.m`、`controller_ro_acceptance.m` 三个文件，均由 §4.1 从对应配置自动生成，**结构、公式与 §3.5–3.7 相同，仅容量常数不同**；8 个目录的控制器脚本与基线逐字节一致（控制器不含光伏/风电容量参数），其余参数（效率、SOC、RO、储罐、电网、权重等）均与基线相同，PCC 上限保持 1000 kW。

| 生成目录（3 个文件：`pv_acceptance.m` / `wind_acceptance.m` / `controller_ro_acceptance.m`） | `pv_acceptance.m` 容量 / 逆变器额定 | `wind_acceptance.m` 容量 | `controller_ro_acceptance.m` |
|---|---:|---:|---|
| `mix_pv000/` | 0 / 0 kW | 1500 kW | 同基线 |
| `mix_pv025/` | 375 / 375 kW | 1125 kW | 同基线 |
| `mix_pv040/` | 600 / 600 kW | 900 kW | 同基线 |
| `mix_pv060/` | 900 / 900 kW | 600 kW | 同基线 |
| `mix_pv075/` | 1125 / 1125 kW | 375 kW | 同基线 |
| `mix_pv100/` | 1500 / 1500 kW | 0 kW | 同基线 |
| `scale_1200/` | 480 / 480 kW | 720 kW | 同基线 |
| `scale_1800/` | 720 / 720 kW | 1080 kW | 同基线 |

（光伏逆变器额定随光伏容量等比例取同值；各工况总容量：前 6 个 1500 kW、`scale_1200` 1200 kW、`scale_1800` 1800 kW。）

### 4.5 `NE_SWRO_CapacityMix.slx`（`capacity_mix/simulink_work/`）
- **作用**：配比仿真的工作模型（运行产物，非手工维护件）。
- **结构**：顶层 43 个模块、类型计数与 §3.8 完全一致；`FixedStep 300`、`StopTime=acceptance_stop_time`；内嵌 3 个 MATLAB Function 脚本来自最后一次构建的工况目录（已核对为 `scale_1800`，光伏 720 kW / 风电 1080 kW）。
- **关系**：由 `run_capacity_mix_simulink.m` 每工况删除重建，仅保留最后一个工况（`scale_1800`）的版本；不参与基线证据清单。

---

## 5. MATLAB 独立复核（`matlab_verification/`）

### 5.1 `run_matlab_verification.m`
- **作用**：无参数函数，独立复算模型方程、电池状态与 28 项验收指标，并核对 Python 摘要、跨平台逐点差异、参数与哈希，结果写入 JSON 与 4 张图；不改动任何配置或模型。
- **输入（只读）**：`config/system_config.json`；`data/acceptance/manifest.json` 与 6 个输入 CSV；`results/acceptance/python/*_timeseries.csv` 与 `python_acceptance_summary.json`；`results/acceptance/simulink/*_timeseries.csv`；`results/acceptance/cross_platform_summary.json`；`simulink_model/NE_SWRO_Acceptance.slx`（哈希与顶层块数）。
- **关键内容**：`sha256_file`（Java `MessageDigest`）；42 项参数审计与 6 项派生量审计；逐点重算光伏/风电/并网截断/RO 产水、压力、回收率、TDS、SEC、电池 SOC/SOH/损耗/吞吐/辅电、EWMA 预测；重算 CV、爬坡 RMS、电量、弃电、利用率、产水、等效循环等指标及 PCC 准稳态电气筛查（电压、变压器负载率、功率因数、无功裕度）；校验 15 项约束并与 Python `checks` 比对；Python–Simulink 25 信号逐点最大绝对差（容差 `1e-6`）。
- **输出**：`results/acceptance/matlab/matlab_verification_summary.json`（含 `parameter_audit`、`derived_audit`、`data_manifest`、`case_results`、`cross_platform`、`monthly_annual` 及 `overall_status`）；`figures/matlab_verification/fig_matlab_verification_consistency.png`、`fig_matlab_annual_monthly.png`、`fig_matlab_dispatch_comparison.png`、`fig_matlab_cross_platform_error.png`。
- **运行方式**：MATLAB 中 `cd matlab_verification` 后执行 `run_matlab_verification`（路径均由 `mfilename` 推导）。
- **关系**：验收链“三平台互证”的 MATLAB 侧，与 Python `compare_platforms.py` 结果重叠比对。

---

## 6. 历史版本文件（`simulink_model/`，2026-05，不参与验收）

这组文件是验收模型之前的研究版实现，保留作溯源，不进入证据清单；与验收链路无调用关系（仅 `模型完善说明.md` 等文档提及）。

| 文件 | 作用与关键函数/模块 | 输入 → 输出 | 关系与状态 |
|---|---|---|---|
| `init_params.m` | 脚本：生成 24 h 夏季晴天 1 s 分辨率气象（`rng(42)`、5 % 概率云遮挡），定义 `PV/WT/BESS/RO/PMS` 结构体，预计算 `P_pv/P_wind/P_re` | 无输入 → 工作区 `ts_irradiance, ts_ambient_temp, ts_wind_hub, ts_feed_temp, ts_feed_tds, ts_P_pv, ts_P_wind, ts_P_re`；PV 532.8 kW、风电 3×2000 kW、储能 5000 kWh/2000 kW、RO 90 m³/h / 1500 kW、PMS 300–1800 kW | 历史链路的前置；`NE_SWRO_System`、`NE_SWRO_OpenLoop`、`NE_RO_Simple` 所需变量均由它提供 |
| `build_model.m` | 脚本：拟建 `new_energy_seawater_desalination.slx`，含 6 个子系统（Weather Data Input、PV Array、Wind Turbine、Battery BESS、RO Desalination、Power Management），`ode4`、步长 1 s、StopTime 86400 s | 依赖 `init_params` 变量 → 模型 | **未完成**：连线注释自述“简化版/需修正”，未注入函数脚本，目标 `.slx` 在工程内不存在；配套源码为 `WindPowerFcn/BESS_Fcn/RO_Fcn/Dispatch_Fcn`（来源关系待确认） |
| `build_model_v2.m` | 脚本：重建 `NE_SWRO_System.slx`，先建块，再经 `sfroot` 把 `pv_simfcn/bess_simfcn/ro_simfcn/pms_simfcn.m` 写入 4 个 MATLAB Function，最后连线；风电用 1-D Lookup（17 个断点 0–26 m/s，3×2000 kW×综合效率） | 依赖 `init_params` 变量 → `NE_SWRO_System.slx`（设定 StopTime 86400、步长 1 s） | 旧版系统主建模脚本 |
| `run_simulation.m` | 脚本：`sim('NE_SWRO_System')`，提取 8 个 `sim_*` 变量，计算波动抑制率并出图、存 MAT | `NE_SWRO_System.slx` → `figures/fig09_simulink_overview.png`、`figures/fig10_simulink_power_balance.png`、`results/simulink_results.mat` | 依赖 `build_model_v2.m` 先建模型；图 9/10 为旧版交付图 |
| `run_all.m` | 脚本：`init_params` → `build_model_v2` → `run_simulation` 一键运行（带 try/catch） | 无 → 同上述三者 | 旧版一键入口 |
| `test_sim.m` | 调试脚本：硬编码 macOS 路径 `/Users/wyz/...`，跑 `NE_SWRO_System` 1 h（StopTime 3600），末尾 `exit` | → 控制台输出 | 仅历史调试；**当前 Windows 环境不可直接运行** |
| `pv_simfcn.m` | MATLAB Function：光伏出力，`T_cell` 含风速修正，`P = 532.8·G/1000·(1−0.0035ΔT)·0.894`，下限 0 | `(Irr, Tamb, Wind)` → `P_pv` | 内嵌 `NE_SWRO_System.slx` 的 `PV_Model`（已核对与文件一致） |
| `bess_simfcn.m` | MATLAB Function：按 5000 kWh/2000 kW、SOC 0.10–0.90、η 0.95 限幅并给出 SOC 变化率（1/s） | `(P_cmd, SOC)` → `(P_actual, SOC_rate)` | 内嵌 `NE_SWRO_System.slx` 的 `BESS_Model`，输出经 Integrator `SOC_Int` 闭合 |
| `ro_simfcn.m` | MATLAB Function：变负荷 RO（渗透压、温度修正、功率比→流量/压力、产水、ERD、SEC）；设计 90 m³/h、65 bar、200 m³/h、120×37.2 m²、泵 0.85、ERD 0.97、预处理 150 kW | `(P_avail, T_feed, TDS_feed)` → `(Q_permeate, SEC, P_ro)` | 内嵌 `NE_SWRO_System.slx` 的 `RO_Model` 与 `NE_SWRO_OpenLoop.slx` 的 `RO_Model` |
| `pms_simfcn.m` | MATLAB Function：简化调度（无持久变量），`P_target = clip(P_RE, 300, 1800)`，余电充储能、缺口储能/切负荷 | `(P_RE, SOC)` → `(P_ro_cmd, P_bess_cmd)` | 内嵌 `NE_SWRO_System.slx` 的 `PMS_Dispatch` |
| `WindPowerFcn.m` | MATLAB Function：风功率分段模型（3×2000 kW、3/12/25 m/s、综合效率 0.97×0.96×0.95） | `v`（轮毂风速）→ `P_wind` | 配套 `build_model.m` 的 `Wind Turbine` 子系统；**未被任何现行 `.slx` 内嵌** |
| `BESS_Fcn.m` | MATLAB Function：储能充放电限幅（5000 kWh/2000 kW、SOC 0.10–0.90、η 0.95），返回 `SOC_rate`（1/s） | `(P_cmd, SOC)` → `(P_actual, SOC_rate)` | 与 `bess_simfcn.m` 近似等价（无 `#codegen`）；未被任何 `.slx` 内嵌 |
| `RO_Fcn.m` | MATLAB Function：与 `ro_simfcn.m` 同式的变负荷 RO 模型 | `(P_avail, T_feed, TDS_feed)` → `(Q_permeate, SEC, P_actual)` | 未被任何 `.slx` 内嵌 |
| `Dispatch_Fcn.m` | MATLAB Function：带 `persistent` 3600 点环形缓冲的移动平均平滑调度 | `(P_RE, SOC)` → `(P_ro_cmd, P_bess_cmd)` | 未被任何 `.slx` 内嵌；`persistent` 在代码生成中受限，已被 `pms_simfcn.m` 取代 |
| `NE_SWRO_System.slx` | 旧版系统模型：顶层 21 块 = 5 From Workspace（`ts_irradiance, ts_ambient_temp, ts_wind_hub, ts_feed_temp, ts_feed_tds`）+ 4 MATLAB Function 子系统 + `Wind_LUT` + `Sum_RE` + `SOC_Int`（积分器，初值 0.5，限幅 0.05–0.95）+ `Scope_Main` + 8 To Workspace（`sim_P_pv, sim_P_wind, sim_P_re, sim_Q_permeate, sim_SEC, sim_P_ro, sim_P_bess, sim_SOC`） | `init_params` 变量 → 8 路 `sim_*` | 由 `build_model_v2.m` 生成；**文件当前保存 StopTime=3600、步长 1 s**（构建脚本写 86400，何时/是否被 `test_sim.m` 改写待确认）；被 `run_simulation.m`/`run_all.m` 使用 |
| `NE_SWRO_OpenLoop.slx` | 开环 RO 测试模型：顶层 8 块 = 3 From Workspace（`ts_P_re, ts_feed_temp, ts_feed_tds`）→ `Sat_RO`（0–1800）→ 子系统 `RO_Model`（内嵌 `ro_simfcn.m`）→ 3 To Workspace（`Out_Qp, Out_SEC, Out_Pro`） | `init_params` 变量 → RO 三输出 | 步长 1 s、StopTime 3600 s；**工程内无对应构建脚本**（来源待确认） |
| `NE_RO_Simple.slx` | 线性简化模型：`P_RE`（`ts_P_re`）→ `Sat`（0–1800）→ `Gain`（0.9）→ `Out_Pro` 与 `Gain_Qp`（1/4）→ `Out_Qp`，无 Stateflow | `init_params` 变量 → 近似功率/产水 | 步长 1 s、StopTime 3600 s；**工程内无对应构建脚本**（来源待确认） |

`simulink_model/slprj/`、`*.slxc` 为 Simulink 编译缓存，不属于模型源码。

---

## 7. 验收状态、交付物与已知差异

### 7.1 验收状态（`results/acceptance/acceptance_evidence_manifest.json`）

- `overall_status = PASS`，`evidence_level = CONDITIONAL`（五类工况及年度基准均为参数化工况，工程应用前须替换为实测数据复验）。
- `python_status / cross_platform_status / matlab_verification_status / capacity_mix_simulink_status` 均为 `PASS`；证据文件 75 项。
- Python 与 Simulink 25 路信号逐点最大绝对差 `5.002220859751105e-11`（容差 `1e-6`）。

### 7.2 主要交付物

- 验收报告：`report/验收技术报告.pdf`（V3.2，115 页）；`Overleaf上传包_验收技术报告V3.2.zip`（XeLaTeX 编译）。
- 证据清单：`results/acceptance/acceptance_evidence_manifest.json`；结果目录 `results/acceptance/{python,simulink,matlab,capacity_mix,robustness}/`。
- 原工程存档（只读，不在本目录内）：`新能源耦合海水处理仿真_原始版_20260901.zip`，SHA-256 `d95553867a5cd1eef611d3ceaef80423ed9090a6f898f7b33471226773fa1ac3`。

### 7.3 已知差异与待确认事项

1. **`NE_SWRO_Acceptance.slx` 当前磁盘版本与构建脚本不一致（待确认是否在改）**：文件最后保存于 2026-12-24 13:49，当前 SHA-256 以 `0cba4eb7…` 开头，与证据清单固定值不一致；经解析，其 `Controller_RO` 有 11 个输入（比 §3.7 多出第 1 个 `data` 输入并接至 `Renewable_Sum`，函数体未使用 `data`），而 `build_acceptance_model.m` 只连接 10 个输入。是否属于有意的控制器改动待确认；运行 `run_acceptance_scenarios.m` 会用当前脚本重建并覆盖该文件。
2. **`build_model.m` 未完成**：目标模型 `new_energy_seawater_desalination.slx` 不存在，脚本内连线注释存在自认待修正项；配套函数 `WindPowerFcn/BESS_Fcn/RO_Fcn/Dispatch_Fcn.m` 未内嵌于任何模型。
3. **`NE_SWRO_OpenLoop.slx`、`NE_RO_Simple.slx` 无构建脚本**：来源（疑为 Simulink 交互搭建）待确认；所需 `ts_*` 变量由 `init_params.m` 提供。
4. **`NE_SWRO_System.slx` 保存的 StopTime 为 3600 s**，与 `build_model_v2.m` 写入的 86400 s 不同，何时被修改待确认。
5. **`test_sim.m` 硬编码 macOS 路径**且以 `exit` 结束，仅作历史调试记录，当前环境不可直接运行。
