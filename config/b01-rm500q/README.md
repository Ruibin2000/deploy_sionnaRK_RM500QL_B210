# B01 对齐的 RK 部署配置

本目录属于独立部署 workspace。新 Spark 的源码获取、环境安装、构建和 core 初始化见根目录 [操作手册](../../操作手册.md)；当前机器复用已冻结的 B01 和原 core，不执行新机初始化。

此入口运行独立编译的 **OAI v2.4.0 + RK 接口/插件补丁**，使用 B01 的 stock UHD4.6、ASN1C、SIMDe 和原九服务 core。它不调用 B01 的原生 gNB，也不调用旧 b200 Compose/GUI 启动脚本。

2026-12-01固定射频验收基线为 **RK-RX45-SNR25-20261201**：实际RX45dB、PUSCH闭环目标25dB、TX69.75dB，n78/3.600GHz/40MHz/106PRB及7DL+S+2UL。`--stats`的新启动默认选择 `gnb.rt.rx45.snr25.conf`，也可显式指定下面两个参数。原冻结清单和验收记录位于 `baselines/RK-RX45-SNR25-20261201/`。2026-12-08迁移后的部署清单位于 `baselines/RK-RX45-SNR25-20261208/`；射频参数不变，启动和核验按新清单检查关键文件hash。Native B01保持独立冻结。

日常启动流程包含 `gui --with-noise --send-cir`，自动发送GUI多径和噪声参数。gNB启动时先施加单位CIR、零附加噪声以便接入；GUI开始发送后使用带噪声动态CIR。已测UL接收端24.5Mbit/s属于GUI关闭、单位CIR、零附加噪声条件，带噪GUI的长期稳定性和吞吐尚未验收。

GUI实时CIR和真实E2统计使用 `live-cir --stats` 与 `config/b01-rm500q/gui`。`--stats`现默认使用RK实时调优配置与同UID专用MPS，参见 [B01_realtime_MPS.md](../../docs/B01_realtime_MPS.md) 和 [B01_GUI_commands.md](../../docs/B01_GUI_commands.md)。在线状态以 `run status` 为准。统计只来自FlexRIC MAC-SM，包含MCS、BLER、DRB速率、106PRB及PUSCH SNR；原始E2验收见 [B01_xapp_stats.md](../../docs/B01_xapp_stats.md)。原 `unit-cir` 文件模式保留，不接收GUI更新。

在部署 workspace 根目录执行：

```bash
# 查询/核验当前链路。
config/b01-rm500q/run status
config/b01-rm500q/run verify

# 从已停止状态启动完整链路；20 个绑定 modem 接口的 ping。
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
# 另一个桌面终端：自动发送带噪声GUI CIR。
config/b01-rm500q/gui --with-noise --send-cir

# 保持 gNB/core，执行10次 CFUN0→1、鲜活鉴权和每轮3个ping，最后在线。
config/b01-rm500q/run re-registration

# 只清理本 profile 的 QMI handle/address/peer route、目标modem、目标gNB及复用九服务。
config/b01-rm500q/run stop
```

所有动作串行持有本 profile 的生命周期锁；AT 独占 primary if02，QMI 使用 direct stock qmicli。不要同时使用其它 AT/QMI 工具。`minimal`、`ldpc`、`unit-cir` 是三个明确阶段；切换阶段须先 `disconnect`、`radio-off`、`gnb-stop`，再 `gnb-start --stage …`、`register`、`connect`、`ping`、`collect`。不要并行运行 B01 gNB或另一个 B210 采集程序。

历史RX40/15dB实验：停止后使用 `run start --stats --stage live-cir --rx-gain-db 40 --pusch-snr-db 15 --count 20`，选择独立的 `gnb.rt.rx40.conf`。原58/15dB对照需显式指定 `--rx-gain-db 58 --pusch-snr-db 15`；无参数的 `--stats`新启动采用已固定的45/25dB。管理命令仍按已记录配置识别实际运行的增益和目标。冻结B01及原 `gnb.rt.conf` 保持不变。历史实测见 `results/rx-gain-40db-experiment.json`；RX40/15dB下手动UL接收端约0.693Mbit/s、DL短测约84.5Mbit/s。此前自动UL被35秒外层截止，不能将该截止当作无线断链证据。

PUSCH20dB对照：停止后使用 `run start --stats --stage live-cir --rx-gain-db 40 --pusch-snr-db 20 --count 20`，选择 `gnb.rt.rx40.snr20.conf`。相比RX40/15dB配置，仅将 `pusch_TargetSNRx10` 从150改为200。用户手动UL接收端约1.32Mbit/s，同期E2 PUSCH SNR均值约20.3dB、首传BLER均值约20.4%、MCS0–2；记录见 `results/pusch-snr20-experiment.json`。

RX40/PUSCH25dB对照：停止后使用 `run start --stats --stage live-cir --rx-gain-db 40 --pusch-snr-db 25 --count 20`，选择 `gnb.rt.rx40.snr25.conf`。相比20dB对照，仅将 `pusch_TargetSNRx10` 从200改为250。用户手动UL接收端约3.44Mbit/s，同期E2 SNR均值约23.6dB、首传BLER均值约9.5%、MCS主要2且最高4；记录见 `results/pusch-snr25-experiment.json`。

固定RX45/PUSCH25dB工作点：使用 `gnb.rt.rx45.snr25.conf`，`att_rx=25`，UHD实际RX45dB；PUSCH目标25dB、P0−90dBm、PUCCH目标20dB、TX69.75dB。单位CIR对照已通过20/20ping，手动UL接收端24.5Mbit/s，同期MCS平均16.6/最高19、首传BLER均值约9.4%、E2报告SNR均值约33.3dB。该带载SNR高于25dB目标，功控跟踪仍需核对；30秒短测不能代表长期稳定性。证据见 `results/rx45-snr25-experiment.json` 和冻结验收记录。部署workspace [操作手册](../../操作手册.md) 包含gNB/UE、带噪GUI和手动iperf指令。

`verify` 在在线状态核验冻结文件、软件/库 hash、实际 RF 读回、实际 loader/maps、鲜活 modem 注册、回程路由并执行3个无线ping；离线状态只核验文件并明确提示未检查在线接入。`status` 不改变 RF/会话。`collect` 导出分阶段的脱敏日志、生成 MIB/SIB1 XER、真实库映射、实时调度和 UPF/ext-DN 路由。

## 文件与凭据

- `gnb.conf` 与冻结 B01 文件字节相同，固定3.600GHz/n78/40MHz/106PRB、TX实际69.75dB，启动含 `-E --continuous-tx`。
- `software.lock.json` 锁定源版本、适配 patch、构建物和库；`images.lock.json` 锁定复用 core 镜像。
- `core-config.template.yaml` 是公共对照，密码为占位；`compose.core-reuse.yaml` 是原 B01 Compose 的最小 overlay。生命周期通过检查 image ID 后 `docker start` 现有容器，不重新初始化数据库。
- `secrets/` 为0700，文件0600且Git忽略；本地真实SIM凭据从B01只读复制。QMI状态属于此目录，与B01自己的会话文件分离。不要复制真实值进模板、文档或终端。
- 原始日志位于私有 `logs/`，完整脱敏本地证据位于 `results/`；可提交的脱敏验收证据位于 `validation/`。

## 重建

已存在的 `build/source` 不会被准备脚本覆盖或reset。官方 RK 和 FlexRIC 从 `references.lock.json` 获取到 `references/`；当前机器的冻结 B01 通过 `references/oai-b01` 只读复用。部署修改均位于本 workspace 的配置、工具、补丁及小型 overlay 中。

```bash
# 不改变现有源码树的独立重建/hash检查。
python3 config/b01-rm500q/tools/prepare_source.py --check

# 仅在 build/source 不存在时重建独立源码树。
python3 config/b01-rm500q/tools/prepare_source.py
bash config/b01-rm500q/build.sh
```

独立E2构建采用相同OAI v2.4/UHD4.6和GPU依赖。两个源码目录存在时准备脚本拒绝覆盖；`--check`使用临时目录检查适配可重建性：

```bash
python3 config/b01-rm500q/tools/prepare_e2.py --check
# 仅当 build/source-e2 与 build/flexric-source 均不存在时：
python3 config/b01-rm500q/tools/prepare_e2.py
bash config/b01-rm500q/build-flexric.sh
bash config/b01-rm500q/build-e2.sh

# 原E2构建完成后，且 build/ran-rt 不存在时：
python3 config/b01-rm500q/tools/build_rt_loader.py
```

FlexRIC、SM库与Python SDK安装在本profile的 `build/`，不改系统安装。E2AP_V2/KPM_V2_03和来源锁见 `e2-source.lock.json`；实测构建物锁见 `e2-software.lock.json`。重新链接后同样须设置该新binary的文件能力并审核更新锁，启动入口不会自动接受新hash。

实时构建 `build/ran-rt` 复用同一个受锁定native executable及原CUDA插件，仅单独构建修复后的CPU CIR loader；`rt-software.lock.json`同时锁定补丁和实际产物。真实GUI动态CIR短时验证已通过，见 `validation/rt-mps/`。UL首传BLER偏高仍未解决，接入/ping通过不能代表LDPC性能达标。

构建只读复用 B01 的 ASN1C/SIMDe/私有构建依赖，UHD头文件和库同时指定stock4.6。RK额外GPU依赖固定已安装的CUDA13.0，RUNPATH指向该私有SDK；CIR静态runtime API必须为13000，LDPC的动态runtime实际maps必须为13.0。构建不安装、更换任何系统库。每次修改/重建后需更新受审查的软件锁并重新验证，旧 hash 不会被启动脚本自动接受。

重新链接会移除 executable 的文件能力；只对新 RK executable 设置 `cap_sys_nice,cap_ipc_lock=ep` 后启动。可由管理员执行 `setcap`，或使用本次已验证的无网络临时 Docker helper：只挂载该单一 executable，`cap_drop=ALL`，仅加 `SETFCAP,DAC_OVERRIDE`，执行 `/sbin/setcap`。不要给全目录/系统文件设置能力。

## 恢复与回滚

普通停止后使用上述 `start --stage unit-cir`。若硬件USB重新枚举，入口按序列号/USB parent重新发现；不依赖ttyUSB/cdc-wdm/wwan数字。MBN已正确时不重新加载、不反复冷启动；若标准审计发现ROW/AutoSel/有效SA78不符，应按报告保留证据并使用已验证恢复流程，完整断电需用户物理操作，不用CFUN冒充。

回滚先执行本 profile 的 `stop`，保留命名数据库卷和私有凭据，再切回原分支。2026-12-01 经用户要求清理部署workspace后，旧 B200/ocudu/实验配置、采集、重复 `env`、历史备份、失败构建及编译中间文件已删除；保留当前 B01 对齐 RK 的源码、补丁、锁定程序、`.venv`、凭据与验收证据。原 RK 6项 tracked变更和OAI39项官方补丁仍完整保留在当前工作树。冻结 Native B01 `/home/nyu/OAI_B210_RM500Q_Baseline` 未修改，17项冻结文件校验通过。清理记录见 `results/cleanup-20261201.json`，部署workspace根目录 [操作手册](../../操作手册.md) 仍适用于当前 RK 入口。不要使用全局reset/prune、删除数据库卷、把B01改为试验目录，或并行启动两套core/gNB。

当前保留版本的未解决问题：长时间 GUI/CIR 加 DL 流量运行中曾出现 UHD late/underflow、UE失步与RRC重建，随后吞吐降到约5–9Mbit/s；重启后恢复。短时验证通过不代表持续负载稳定性已解决，诊断见 `results/incident-20261201T220012.json`。

若需要退回B01原生对照，只能在本 RK gNB完全停止后按B01已实测的分步入口串行运行；这不算RK验证。完整物理冷启动、神经接收机/解映射、GUI射线多径CIR的RF效果、复杂噪声、30分钟稳定性与持续吞吐均为独立未验收项目。
