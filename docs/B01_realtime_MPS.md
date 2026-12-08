# B01 + RK 实时调优与 GUI MPS

2026-12-01，America/New_York。本次在独立profile中合并RK实时运行策略。冻结B01、原始E2配置和已验收的binary/库均保留；状态以 `run status` 为准。

## 启动与停止

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/run start --stats --stage live-cir --count 20
```

在同一用户的桌面终端启动GUI：

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/gui
```

`--stats`现在默认使用固定工作基线 `gnb.rt.rx45.snr25.conf`（实际RX45dB、PUSCH目标25dB）：先启动并验证本profile的MPS，再启动gNB和E2 xApp。GUI入口核对实际gNB PID已连接该MPS，GUI初始化后再次核对自身成员身份。原 `gnb.rt.conf`（RX58/目标15dB）仍保留作对照。日常GUI使用 `--with-noise --send-cir`；固定清单和单位CIR验收见 `config/b01-rm500q/baselines/RK-RX45-SNR25-20261201/`。不要对这套native流程使用旧root/Docker MPS启动脚本。

```bash
config/b01-rm500q/run verify
python3 config/b01-rm500q/tools/mps_runtime.py status
config/b01-rm500q/run stop
```

停止会先关闭本profile记录的GUI/中继，再停止gNB、RIC/xApp及专用MPS，最后停止复用core；数据库卷保留。MPS有客户端时拒绝直接quit。普通管理命令按进程记录选择实际配置。

## 合并的运行策略

| 项目 | 当前设置 |
|---|---|
| TX准备时序 | `sl_ahead=8`，30kHz SCS下4ms |
| UE响应时序 | `min_rxtxtime=8` |
| L1 RX/TX | CPU5 / CPU6，沿用OAI实时优先级 |
| RU/USRP同步TX路径 | CPU7 |
| RU OFDM workers | CPU8、9 |
| PHY处理池 | CPU15–19，共5个worker |
| gNB默认/辅助线程 | CPU13、14；显式L1/RU/worker绑核覆盖默认mask |
| 专用MPS controller/server线程 | CPU0–4，避免与RAN实时核和GUI争用 |
| GUI及其计算子线程 | CPU10–12，普通调度 |
| GPU共享 | 同UID专用MPS；gNB上限80%，GUI上限20%；GUI使用Below Normal客户端优先级 |
| GUI负载 | 显示采用栅格化、20FPS、关闭OptiX去噪；CIR继续使用GPU射线追踪，100000 samples/src，最多每0.5秒更新 |

MPS百分比是客户端资源上限，优先级是驱动调度提示，并非硬实时预留保证。NVIDIA说明见 [环境变量](https://docs.nvidia.com/deploy/mps/latest/appendix-environment-variables.html)。

本机CPU拓扑启动前核对：RAN所用CPU为高容量核；GUI使用独立核。没有修改系统CPU governor、IRQ affinity、内核或全局调度配置。专用管道为 `/tmp/rk-b01-mps-1000`，0700；日志在profile私有 `logs/mps/`。只清理有PID/启动时间/UID记录且已退出的本profile旧端点。

旧版 `--reorder-thread-disable` 不属于此OAI v2.4接口，未照搬。旧TX-writer可选补丁及旧24PRB timing-driver未加载；当前使用冻结USRP源码的同步TX路径，位于已固定的RU CPU7。

## 保留的B01条件

仍为OAI v2.4.0、stock UHD4.6和原九服务core。3.600GHz/n78/40MHz/106PRB、FFT1536、46.08MS/s、`-E --continuous-tx`、TX69.75、internal clock/time和原物理连接保持原设置。初始时序验收使用RX58/目标15dB，后续用户固定的工作基线为RX45/目标25dB；历史对照保留。没有复制旧24PRB配置的频率、PRACH、功率或DNN。

`gnb.rt.conf`由 `gnb.e2.conf` 加六项明确时序/绑核设置生成；启动时按 `tools/realtime_profile.py` 的白名单精确校验。`gnb.conf`仍与冻结B01逐字一致，`gnb.e2.conf`仍受原E2软件锁保护。native executable及CUDA插件继续复用原受锁定文件。`build/ran-rt`只替换CPU侧 `libcir_zmq.so`，其余库与原E2构建逐字一致；hash见 `rt-software.lock.json`。启动参数显式指定插件与CIR loader路径，运行时再次核对maps，避免软链接executable默认加载旧目录。

独立重建入口为 `python3 config/b01-rm500q/tools/build_rt_loader.py`；输出目录存在时拒绝覆盖。它对原E2的CIR loader应用 `patches/cir-zmq-realtime.patch`，使用缓存编译参数重建一个CPU库。修复包括：在锁外线性解析并完整验证JSON，用短临界区整体发布CIR，使用优先级继承mutex，并为RX/TX读取线程分别保留快照。无效更新保留整个上一份CIR。原实现逐个索引cJSON链表、在公共mutex内解析，且返回可被另一读线程覆盖的公共缓冲区。离线测试验证并发快照隔离、拒绝无效更新、真实GUI客户端ACK及48-tap单位CIR的CUDA位精确结果。GPU pinned-memory试验未改善硬件时序，已撤出当前构建。

## GUI与统计修复

- 删除原强制no-MPS的GUI环境；gNB和GUI必须属于同一专用MPS server。
- MPS服务线程与gNB辅助线程分别隔离，保留L1/RU/worker的RR97和指定核。
- 修复初始暂停场景的CIR重建可能被节流跳过的问题：启动时补做一次真实计算，仍默认不发送CIR、不播放动画。
- 统计按真实RNTI分组，避免重接入期间多个RNTI都叫 `UE 0` 而混入同一条曲线。
- 小统计面板、断流空坐标轴与等待提示继续保留；轴标BLER明确为MAC滤波值。
- GUI控制区明确提示“normalized taps / added noise fixed to0”。默认启动使用单位功率taps和零附加噪声；后续新增 `gui --with-noise --send-cir`，使GUI噪声参数透传并自动发送CIR，详见GUI命令文档。E2显示的是gNB上行PUSCH调度侧SNR，不能当作UE下行SINR或期望它与路径增益单调对应。

## 验证与证据

初始调优通过20/20无线ping和实际MPS成员检查；第一轮真实GUI/CIR运行70/70 ping、69/69 CIR ACK，但仍有5个underflow和1221个late标记，因此未记作时序通过。进一步隔离MPS和gNB辅助线程后，单独打开GUI达到70/70 ping、无新增UHD报错；此轮无CIR发送，未用它冒充动态CIR验收。后续真实发送仍失败，pinned-memory试验也未改善时序，未作为最终构建。

修复CIR loader后，2026-12-01 21:06:04–21:06:54 UTC的真实GUI动态CIR测试通过：45秒GUI运行、69/69 CIR ACK、70/70无线ping，新增UHD late/underflow、RX overflow及UL failure均为0。实际MPS server同时包含gNB和GUI PID，GUI运行于CPU10–12。随后 `run verify` 再次通过实际RF读回、库映射、新鲜E2统计和3/3无线ping。结果位于 `validation/rt-mps/`。验证结束后关闭GUI并恢复单位CIR；gNB/core/UE/MPS保持在线。

UL首传BLER偏高尚未解决。历史原生B01 CPU和迁移CPU路径较低，而单独CUDA LDPC、尚无GUI/CIR时已出现较高重传比例；当前修复后的单位CIR运行仍能看到高MAC BLER。现有证据只定位到CUDA路径相关差异，尚不能断定GPU解码算法、接口或实时处理中的具体原因。此次不调整RX gain、噪声或统计值来掩盖问题。GUI PUSCH SNR不能替代解码SINR，ping成功也不能证明首传性能正常。

验证脚本 `tools/verify_mps_gui.py` 会实际打开GUI、开启射线CIR更新并执行无线ping，必须同时满足真实CIR ACK、共同MPS成员身份、无新增UHD标记/overflow/UL failure才通过；结束后关闭验证GUI并恢复单位CIR。它只用于明确的硬件验证，不会由普通GUI启动自动执行。

## 回滚与UL流量

完整 `run stop` 后，可以使用原已验收的 `run start --stage unit-cir --count 20`；它使用原binary/文件单位CIR。需要保留E2、恢复原B01时序时使用 `run start --stats --baseline-timing --stage unit-cir --count 20`；该对照路径不启动GUI。`--stats --legacy-cir-loader`用于保留新的时序/MPS而切回原CIR loader做诊断对照。

UE地址可能在重连接后改变，UL iperf应读取本次地址：

```bash
# 一个终端保持服务端运行：
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203

# 另一个终端，位于仓库根目录：
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
ip route get 192.168.79.135 from "$UE_IP"
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1
```

路由应为本次modem接口；GUI DRB速率与iperf应用层吞吐统计口径不同。
