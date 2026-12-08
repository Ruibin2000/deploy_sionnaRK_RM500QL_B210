# B01 profile：启动 gNB / Quectel / GUI CIR

当前固定工作基线是 **RK-RX45-SNR25-20261201**，实际RX45dB、PUSCH目标25dB；日常流程使用带噪声GUI并自动发送CIR。在线状态以 `run status` 为准。`--stats`默认采用该工作点、RK时序、CPU隔离和专用MPS，完整说明见 [B01_realtime_MPS.md](B01_realtime_MPS.md)。原E2统计验收见 [B01_xapp_stats.md](B01_xapp_stats.md)。

所有终端先进入：

```bash
cd /home/nyu/Sionna_RK_workspace
```

## 1. 启动 core 和可接收 GUI CIR 的 gNB

```bash
config/b01-rm500q/run core-start --stats
config/b01-rm500q/run gnb-start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25
```

`--stats`先启动并验证同UID专用MPS，再启动本profile的原生FlexRIC RIC、E2-enabled gNB及只读MAC统计xApp。当前使用 `gnb.rt.rx45.snr25.conf`，保留 `sl_ahead=8/min_rxtxtime=8` 和分核，以B01为对照设RX45dB、PUSCH目标25dB。原配置和构建单独保留。gNB后台运行，入口等待NGSetupResponse、实际RF读回、CUDA LDPC初始化、RX/TX真实CIR调用，并核对gNB实际加入MPS。`live-cir`向原生5555端口施加单位tap、零附加噪声初始CIR，GUI就绪后再切换到带噪多径。

保持3.600GHz/n78/40MHz/106PRB、7DL+S+2UL，`-E --continuous-tx`、stockUHD4.6、46.08MS/s、FFT1536、TX69.75/RX45和原有物理衰减。不要启动旧b200/24PRB脚本或另一套core/gNB。

## 2. 开启 Quectel UE并建立数据会话

```bash
config/b01-rm500q/run register
config/b01-rm500q/run connect
config/b01-rm500q/run ping --count 20
config/b01-rm500q/run status
```

`register`会把已正确配置的RM500Q-GL从CFUN0置为CFUN1，检查SIM-ready、实际SIM身份、ROW/AutoSel0、n78能力和完整小区锁。保持现有MBN，不重载、不刷机。`connect`动态发现实际QMI设备和接口，记录本profile的CID/handle与实际分配IPv4；只添加测试peer /32，不改宿主默认路由/DNS。

如需合并第1、2步，可以使用：

```bash
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
```

## 3. 在本地图形桌面的新终端启动 GUI

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/gui --with-noise --send-cir
```

该命令启用GUI噪声，并在就绪后自动播放/发送CIR。需要暂停、零附加噪声对照时，另选：

```bash
config/b01-rm500q/gui
```

日常命令中的 `--with-noise` 让中继完整透传GUI的噪声参数；`SNR offset (dB)` 与 `Max noise std (dB)` 控件生效。当前初始值分别为-50和-4。窗口中会显示 `GUI noise enabled`。不带 `--with-noise` 时使用零附加噪声对照模式。两种模式均保留MPS与CPU隔离。只有GUI启动后且发出CIR，噪声才应用到gNB。

此入口核对gNB已加入本profile MPS，然后让GUI加入同一server；GUI运行于CPU10–12、普通调度、MPS20%上限和较低客户端优先级。gNB、core、RIC/xApp由前面的 `run` 命令启动。场景显示采用栅格化、20FPS；CIR继续使用GPU射线追踪。GUI初始化后即使保持暂停，也会完成一次CIR计算供手动发送。

连接关系：`GUI -> 127.0.0.1:5556（中继） -> 127.0.0.1:5555（原生gNB cir_zmq）`。统计独立走 `gNB E2 -> FlexRIC -> xApp -> 127.0.0.1:5558 -> GUI`，默认显示上下行MCS、BLER、DRB速率以及上行PUSCH SNR；按用户要求不再绘制PRBs。DRB速率纵轴初始为0–100Mbit/s，随实测峰值自动扩展（15%余量，向上取整到10Mbit/s）；逐帧刷新该纵轴，修复原绘图库首次固定0–1后不再更新的问题，横轴缩放/拖动保留。统计完全来自E2，不从Quectel读取；当前MAC-SM没有直接SINR字段，暂不显示SINR。PUSCH SNR图只有上行曲线，下行留空。

右侧按一列排列CIR与四张统计图，窗口间隔10逻辑像素。宽度约为视口的46%、最大600逻辑像素，图高按可用高度分配；字体缩至约80%。在1054×1000视口，每张图约485×194；1920×1010下约600×196，避免图表之间大块空隙和底部裁切。轴标 `UL SNR (dB)` 指E2的PUSCH SNR。没有UE、E2数据过期或连接断流时保留空坐标轴和状态提示，新数据到达后恢复曲线；不以旧值或零值冒充实时测量。

不带选项的GUI默认动画暂停、自动CIR发送关闭；日常命令通过 `--send-cir` 自动开启。手动操作时展开 **Channel emulator**：

1. 必要时点 **Request config**，应得到FFT1536、SCS30000、frequency3600000000、14 symbols、48 taps。
2. 等场景/路径计算完成后，点 **Send CIR** 单次发送。终端应出现 `Received CIR acknowledgment from channel emulator server.`，中继输出 `ack=True`。
3. 连续更新时，勾选 **Send CIRs to channel emulator**，再点 **Play** 或移动UE。当前更新间隔为0.5秒。

默认模式中继保持GUI生成的taps、norms和delay indices，将附加噪声固定为0；使用 `--with-noise` 时完整透传噪声参数，GUI噪声控件生效。GUI真实射线追踪CIR采用RK原有归一化语义，具有多径/相位/时变效果，不应当作仍在使用单位通道。GUI RT scene通过本profile的标准API适配入口固定3.600GHz；没有修改已安装的GUI包。CIR采样带宽由FFT1536×SCS30k得到46.08MS/s。

## 4. 检查、恢复单位信道、停止

```bash
# 仅查询实际gNB ZMQ配置。
.venv/bin/python config/b01-rm500q/tools/cir_control.py config

# 发送GUI CIR期间观察无线连通；接口名以status/QMI实际结果为准。
config/b01-rm500q/run ping --count 20

# 先暂停自动发送或关闭GUI，再恢复单位tap、零附加噪声。
.venv/bin/python config/b01-rm500q/tools/cir_control.py unit

# 检查RF、实际库映射、注册、数据；会执行3个绑定接口ping。
config/b01-rm500q/run verify --stats

# 只读取一条新鲜E2统计，不产生测试流量。
.venv/bin/python config/b01-rm500q/tools/stats_snapshot.py
```

关闭GUI窗口或在其终端按Ctrl+C，只停止本次GUI/中继，gNB保留最后收到的CIR；不会自动恢复单位CIR。完整关闭时先关GUI，再执行：

```bash
config/b01-rm500q/run stop
config/b01-rm500q/run status
```

要恢复先前已验收的文件单位CIR路径，应在停止后使用 `run start --stage unit-cir --count 20`。文件模式不接收GUI实时CIR。

## 验证范围

当前RX45/PUSCH25dB工作点的单位CIR、零附加噪声对照：20/20ping，手动UL接收端24.5Mbit/s，MCS平均16.6/最高19、首传BLER均值约9.4%。冻结证据位于 `config/b01-rm500q/baselines/RK-RX45-SNR25-20261201/`。带噪GUI会改变信道条件；该24.5Mbit/s不能作为带噪GUI的吞吐验收，长时间时序稳定性仍待验证。

旧 `unit-cir` 路径的10/10真实硬件接入验收仍保留。初始 `live-cir --stats` 验证覆盖B210/Quectel接入、20/20无线ping、上下行短时TCP和216条真实GUI订阅/历史数据，当时没有自动打开GUI窗口。历史证据位于 `config/b01-rm500q/validation/e2-stats/`。

后续实时修复已实际打开GUI，在45秒窗口中自动计算并发送69次射线CIR，69次全部ACK；同时70/70无线ping，无新增UHD late/underflow、RX overflow或UL failure。gNB与GUI实际属于同一私有MPS；原CPU侧CIR loader的持锁解析与共享读取缓冲已修复。结束后关闭验证GUI并恢复单位CIR。新证据见 `validation/rt-mps/` 和 [B01_realtime_MPS.md](B01_realtime_MPS.md)。这是短时连通与时序验证，尚未验收持续吞吐或CIR/SINR标定；CUDA LDPC路径的UL首传BLER偏高仍未解决。

GUI中继日志仅保存到本profile私有 `logs/gui-cir-*`。gNB/AT/QMI日志与凭据仍按原profile权限保留；所有原有RK修改和B01冻结文件保持不动。

## DL iperf

GUI使用 `gui --with-noise --send-cir` 启动后保持运行。另一个终端启动服务端：

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

仓库根目录的第三个终端读取本次UE地址并运行30秒下行TCP：

```bash
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

`-R`使ext-DN向UE发送数据。GUI中观察DL DRB rate、DL MCS及DL BLER；DRB与iperf应用吞吐口径不同。

UL使用同一服务端，待DL结束后执行：

```bash
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```
