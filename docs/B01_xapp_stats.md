# B01 GUI 的真实 E2 统计

2026-12-01，America/New_York。本文记录初始E2统计验收及当时的关停状态；当前状态以 `run status` 为准。E2构建与原先通过10次重注册的构建分别保留。后续RK时序、MPS及真实GUI动态CIR验证见 [B01_realtime_MPS.md](B01_realtime_MPS.md)。

## 启动

在 `/home/nyu/Sionna_RK_workspace`：

```bash
config/b01-rm500q/run start --stats --stage live-cir --count 20
# 本地图形桌面的另一终端：
config/b01-rm500q/gui
```

`--stats`管理本profile的RIC、E2-enabled gNB和只读统计xApp。完整分步启动、发送CIR、恢复单位CIR和停止见 [B01_GUI_commands.md](B01_GUI_commands.md)。不带 `--stats` 的原构建仍可在停止后通过 `run start --stage unit-cir --count 20` 启动。管理动作依据已记录的binary自动选择正确构建；`run stop`只清理本profile服务，保留数据库卷。

## 来源与显示口径

数据路径为 `gNB E2 MAC indication → native FlexRIC RIC → Python xApp → ZMQ localhost:5558 / ue_stats → installed GUI subscriber`。订阅MAC-SM ID142，间隔10ms，约100ms取样/发布一次。GUI统计不使用Quectel AT/QMI信号数据，不使用假数据，不订阅其它gNB。xApp核对PLMN00101和gNB ID3584。

| GUI项目 | 真实E2来源与单位 |
|---|---|
| MCS，上/下行 | OAI MAC `ul_bler_stats.mcs` / `dl_bler_stats.mcs`，范围0–28 |
| BLER，上/下行 | 同一MAC统计的BLER，比例0–1 |
| DRB rate，上/下行 | MAC LCID4–63的RLC-PDU累计字节之差 / 原生测量时间之差，Mbit/s |
| PRBs，上/下行 | MAC `current_rbs` 快照，坐标0–106；不是时段平均资源占用率 |
| gNB UL PUSCH SNR | E2 `pusch_snr`，即OAI `sched_ctrl.pusch_snrx10/10`，dB；仅上行曲线 |

DRB速率排除SRB、MAC padding和HARQ重传，可能包含RLC头与RLC重传，不等同于IP/应用Goodput。为兼容GUI协议，JSON键仍为 `goodput_up/down`，界面已明确标为DRB rate，纵轴按实测值自动扩展。首个样本、计数器重置时不填速率；没有UE或超过1秒无新E2测量会清空数据；GUI超过1.5秒收不到任何统计包也会清空历史，避免把断流误认为实时值。

MAC BLER是首传失败/进入首次HARQ重传比例的滤波值，每10帧更新：`0.9*old + 0.1*(delta round1/delta round0)`，没有新TB时可能保留旧值。它不是HARQ用尽后的最终丢包率。后续GUI按真实RNTI分别显示，避免重注册时多个上下文混入同一条 `UE 0` 曲线。CUDA LDPC路径在无GUI/CIR的历史测试中已出现较高UL首传重传比例，不能全部归因于GUI，也未宣称本次MPS修复已解决它。

后续GUI修复：原包会在历史为空时隐藏整个统计面板。现在断流后保留面板与空坐标轴，显示等待/过期状态，恢复数据后重新绘制真实曲线。默认由510×230缩小为400×130逻辑像素/图，并适配窗口高度；`UL SNR (dB)`为PUSCH SNR的紧凑轴标。空面板已使用软件EGL离线实际绘制，未重新开启RF。

现有MAC-SM提供PUSCH/PUCCH SNR，没有直接SINR字段，按用户要求暂不增加SINR，不改无线配置去请求新测量，也不从Quectel补充。OAI的PUSCH SNR包含调度侧归一化处理，不能把它直接改名为接收端SINR。SNR是MAC持有的最近值，不保证每条E2消息对应一次新PHY测量。PUCCH SNR保存在E2发布消息中，默认图显示PUSCH SNR。

## 构建和最小适配

OAI基础仍为B01 v2.4.0 `91e7030cf8adefce502f0701fb7aaa1d512379df`，使用已适配RK插件的独立源树。stock UHD4.6、ASN1C/SIMDe和GPU CUDA13.0保持原迁移设置。新增 `build/source-e2`、`build/ran-e2`，原 `build/source`、`build/ran` 未覆盖。`gnb.e2.conf`等于冻结B01配置的完整原字节加一段loopback E2设置，频点、40MHz/106PRB、FFT1536、46.08MS/s、TX/RX增益、时钟和core均未改变。

FlexRIC固定RK本地子模块提交 `1f571c18b81deeb627ffce1102fea3f9da3f62a7`，E2AP_V2/KPM_V2_03。本profile私有安装不使用系统全局SM库或旧容器SDK。RAN适配仅修复版本间 `fr_args_t.ip` 接口、为MAC观察加调度锁，以及将原来读取LCID3的字节统计改为真实DRB LCID4–63之和；不改调度策略、PRACH或UHD驱动。

SDK适配增加显式私有配置/SM路径入口，并补齐嵌套gNB ID的SWIG类型。源码/软件锁、两个patch和准备/构建入口位于 `config/b01-rm500q/`。FlexRIC的历史上游单测fixture与此环境不兼容，构建明确 `UNIT_TEST=FALSE`，未宣称其上游全套测试通过。

停止入口先请求xApp正常退出，再依次停止gNB/RIC。实测发现SDK清理可能等待不返回，因此停止入口对核对过PID、启动时间和命令行的本次进程执行有界INT/TERM/KILL退出，并检查进程消失；不会终止其它RIC或xApp。

无线失败后QMI旧handle/CID可能失效并返回NoEffect或超时。断开流程现在先用新客户端查询packet-service状态，明确disconnected时直接清理本profile记录的地址和peer路由；stop失败且状态仍活动/未知时保留记录。用户本次要求关闭后已确认CFUN0、gNB/RIC/xApp和九core停止，QMI残留与端口清理完成，数据库卷保留。

## 实测证据与限制

真实B210 + RM500Q、单位初始CIR、CUDA LDPC/CIR下，E2Setup、MAC订阅、UE注册/PDU和20/20绑定wwan0的无线ping全部通过，RTT平均25.905ms。实际进程映射包含本profile的E2 SM、CUDA插件、stock `libuhd.so.4.6.0` 和CUDA13.0 runtime。

使用实际安装GUI的订阅类与历史处理函数接收了216条真实样本，并执行上下行各8秒TCP：

| 流量方向 | 流量期间统计样本 | 应用层接收速率 | DRB瞬时峰值 |
|---|---:|---:|---:|
| 上行 | 120 | 1.381 Mbit/s | 1.543 Mbit/s |
| 下行 | 86 | 49.800 Mbit/s | 109.041 Mbit/s |

两方向均观测到PRB106，MCS有实际变化。上述是短时功能验证，不是稳定吞吐验收；下行TCP有393次重传，不能据此宣称性能达标。core仍保留B01配置的20Mbps session AMBR，本次下行应用接收速率超过该值，说明本次没有证明AMBR限速生效。未为得到统计而修改core或无线参数。

216条真实样本的回放验证了自适应速率轴、PRB106范围、无新包超时清理和stale消息清理。SNR另有真实E2消息检查。没有自动打开图形窗口，验证覆盖实际订阅与GUI历史数据处理；没有把窗口渲染或射线多径CIR的RF效果记为通过。

可审查证据位于 本地忽略目录 `config/b01-rm500q/validation/e2-stats/`（公开的汇总验收见 [acceptance.json](../config/b01-rm500q/baselines/RK-RX45-SNR25-20261201/acceptance.json)）；原始日志、SQLite数据库和测量流水仅留在本地忽略的 `logs/` / `results/`，真实SIM凭据未提交。
