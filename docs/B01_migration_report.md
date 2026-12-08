# B01 → Sionna RK 实测迁移报告

日期：2026-12-01，America/New_York。分支 `migration/b01-rm500q-20261201`。

后续状态：当前已停止实验gNB/core/RIC/xApp，modem CFUN0并移除自己的QMI/peer路由。下文“保持在线”和validation/final-status记录的是原三阶段验收完成时状态。随后新增的独立E2构建及GUI统计另有真实硬件验证，见 [B01_xapp_stats.md](B01_xapp_stats.md)；GUI射线多径CIR尚未做RF验收。重启命令见 [B01_GUI_commands.md](B01_GUI_commands.md)。

**结果：通过。** 独立构建的 RK gNB 已服务真实 B210（328B021）与 RM500Q-GL；CPU、CUDA LDPC、CUDA LDPC＋单位 CIR 三阶段均完成真实5G SA注册、PDU/IP与20/20无线ping。最终 GPU＋单位 CIR 路径完成10/10连续重注册，每轮鲜活AUSF/AMF成功及3/3无线ping，合计30/30。最终gNB PID **771994**、九服务core及最后QMI会话保持在线。

## 软件、来源和修改

按用户补充“软件 UHD 等完全参照 B01”，最终采用原生aarch64构建，OAI基础固定为B01 v2.4.0提交 `91e7030cf8adefce502f0701fb7aaa1d512379df`；GCC13.3、CMake3.28.3、Ninja1.11.1、ASN1C/SIMDe及stock UHD `4.6.0.0+ds1-5.1ubuntu0.24.04.1`与B01相同。头文件和库同时显式固定。USRP驱动、PRACH和frame-parameter原源码hash与B01逐字一致；实际进程映射为 `libuhd.so.4.6.0`。没有运行B01的原生gNB，没有使用UHD4.8镜像启动RF。

RK来源是1.3.2 / `37ef3311e9a6ccb5f1ecd4df2cba970917539a86` 的接口/插件代码，保留其receiver/demapper、LDPC thread接口、channel hooks、MAC接口，并适配到v2.4。原RK OAI `207aac94…` 对应的39项staged修改均能由官方patch逐文件重建，不再将其当作未知用户PHY补丁；原checkout及既有修改保留。新source来自独立archive；未reset RK ext/OAI或冻结B01。

适配集中于7个冲突文件的版本接口、构建规则和初始化/清理位置；较新PRACH-list处理不移植到v2.4，继续使用B01原实现。两处GPU执行日志、一个静态CUDA runtime版本查询及MIB/SIB1 XER输出只提供证据，不更改IQ或编码算法。完整可审查patch与源码hash清单位于profile `patches/`、`plugins.snapshot.sha256.json`、`software.lock.json`。独立重建检查已通过。

B01的CPU路径没有CUDA，因此GPU依赖是RK特有的新增项：GB10/driver580.178.04，nvcc13.0.88；最终LDPC动态runtime固定13.0.96，CIR静态runtime API实测13000。首次预试发现系统默认动态runtime为13.5，随后在本profile RUNPATH隔离固定13.0，并重新跑完全部三阶段。未更换系统CUDA/UHD/内核。MPS未启动，最终状态记录在各阶段network-runtime.json；这不算MPS验收。

旧b200最终Compose解析确认24 PRB、缺少-E、容器71/73地址、旧线程池和CIR参数。新路径直接运行新native RK executable，argv中明确 `-O config/b01-rm500q/gnb.conf -E --continuous-tx`，最终增加CUDA LDPC与单位CIR选项；不经过旧entrypoint/options字符串，未挂载旧timing-driver，未启用旧CPU affinity变量。实时文件能力为cap_sys_nice,cap_ipc_lock=ep，实际L1/RU/worker RR97。

## 实际无线、广播和数据路径

固定n78、中心3600000000Hz、40MHz、106PRB、SCS30kHz；SSB639936/3599040000Hz，PointA638728/3580920000Hz。启动和实际UHD读回FFT1536、CP108/132、threequarter_fs=1、RX/TX46.08MS/s、MCR46.08MHz、RF BW40MHz、TX69.75dB、RX58dB、TX/RX与RX2，clock/time均internal。没有改频率、PRB、带宽、增益或原有两支路标称40dB衰减。授权/链路预算依据仍是本实验用户与专家确认；未伪造实测功率/最小损耗。

从本次gNB实际生成的结构导出MIB/SIB1 XER，并解析确认kSSB=8、CORESET0=12、searchSpaceZero=0、offsetToPointA=80和BWP28875。各阶段的XER及协议片段在 `validation/stages/`。PRACH→RA-Msg2/RAR→Msg3→Msg4 ACK→RRCSetupComplete→安全/NAS→新AUSF成功/AMF注册→PDU/IP→无线ping有对应新日志。广播XER是gNB实际生成结果，未将离线推导冒充独立空口抓包。

Modem实测型号/固件为RM500Q-GL / RM500QGLABR13A03M4G，ROW_Commercial selected/activated、AutoSel0、NR5G/n78/disable_mode0、SIM-ready后有效SA policy/capability含78，唯一CID1 IP/oai，完整PCI0/639936/30/78锁、save_ctrl0,0。无需重载MBN或物理冷启动；实际SIM身份仅在私有文件中核对。没有SIM编程、刷固件、raw NV或SQN重置。

复用原B01九个digest固定的arm64容器和既有MySQL命名卷，未recreate或重新初始化SQL。原生gNB实际使用宿主bridge .129，N2/N3指向AMF .132与UPF .134，收到NGSetupResponse。ext-DN回程12.79.0.0/24经192.168.79.134，UPF tun0 .1/24。QMI按USB parent动态发现，本次实际UE12.79.0.2/32、wwan0、qmi_wwan/raw-IP；仅建立peer192.168.79.135/32路由。route get明确dev=wwan0、source=实际UE IP，peer非本地地址；所有ping绑定实际modem接口，未绕经宿主Ethernet/Wi-Fi/bridge。宿主default route/DNS未修改。

## 各阶段实测

以下均来自最终同一build hash；不是B01历史成绩。

| 阶段 | gNB PID | 绑定wwan0 ping | RTT min/avg/max |
|---|---:|---|---|
| RK 最小 CPU 路径 | 766449 | 20/20，0%丢包 | 18.166/20.601/22.679 ms |
| 仅启用 CUDA LDPC | 769145 | 20/20，0%丢包 | 18.164/25.829/34.589 ms |
| CUDA LDPC + 单位 CIR | 771994 | 20/20，0%丢包 | 19.392/26.419/35.384 ms |

CUDA阶段maps包含本profile libldpc_cuda.so，日志出现真实CUDA_LDPC completed调用；CPU阶段实际加载libldpc.so。最终CIR阶段maps包含libchn_emu.so、libcir_file.so，RX/TX真实CUDA调用都记录slot23040/frame460800、首符号1668/其它1644、1 tap、sigma0/0，并在modem RF1之前等待其10秒初始旁路结束。不能把该初始旁路期间接入算作CIR通过。

单位CIR配置为norm1、tap1+0j、delay0、sigma0。直接调用最终CUDA库的离线测试覆盖23040样本slot、460800样本frame、首尾及跨环形边界，单位传输最大IQ误差0；额外仅离线gain2对照亦精确匹配，能排除测试实际旁路。没有将该gain2控制用于RF，没有叠加40dB数字衰减或人工多径/时延。

## 10次重复注册

最终路径：CUDA LDPC＋单位CIR。期间core/gNB保持运行，仅断开自己的QMI，再CFUN0→1；并非物理冷启动。所有轮次PID=771994、配置SHA `a23183215bd35dfd07ea8613bb80f388e595be0a75da6188296ddaa8384ab501`、binary hash及软件/库锁hash相同。注册耗时min/avg/max=3.237/3.2521/3.263秒，10/10通过；每轮新的认证/注册证据、完整小区锁、实际QMI IP/路由和ping输出均保留。

| 轮次 | 注册时间 | 新core证据 | 实际UE / 接口 | ping | RTT平均 |
|---:|---:|---|---|---|---:|
| 1 | 3.262 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 19.465 ms |
| 2 | 3.257 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 20.399 ms |
| 3 | 3.237 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 18.578 ms |
| 4 | 3.258 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 20.778 ms |
| 5 | 3.253 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 20.842 ms |
| 6 | 3.263 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 19.845 ms |
| 7 | 3.256 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 21.065 ms |
| 8 | 3.244 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 19.715 ms |
| 9 | 3.240 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 19.171 ms |
| 10 | 3.251 s | 新 AUSF 成功 + AMF registered | 12.79.0.2 / wwan0 | 3/3 | 20.713 ms |

完整脱敏明细：`config/b01-rm500q/validation/ten-reregistrations.redacted.json`；每轮core成功片段：`validation/cycles/`，完整本地core记录：`results/cycle-XX.core.redacted.log`。最终verify再次通过3/3 ping；final-status显示CFUN1、C5GREG0,1、完整小区锁、九core healthy和本profile QMI session存在。

## 保留状态、入口与范围

唯一入口是 `config/b01-rm500q/run`：`status`、`verify`、`start --stage unit-cir`、`stop`、`re-registration`；分阶段动作和恢复/重建/回滚详见profile README。`start --stage minimal`完整编排已实测，最终unit-CIR按同一入口的分步函数完成，不虚称另外试跑了在线重复start。停止入口由相同已实测的disconnect/CFUN0/owned-PID stop和已校验core容器ID组合；最终按要求未执行整套stop，保留在线。

原RK tracked patch/index、ext/OAI、ext/UHD与迁移前私有快照逐字相同；B01 tracked状态干净，冻结清单全部hash通过，数据库只发生正常鉴权SQN推进。私有备份 `/home/nyu/Sionna_RK_workspace/.preparation-archive/b01-migration-20261201T183724Z/`；历史受权限保护文件未强取或更改。秘密目录0700/文件0600、Git忽略，并增加本地exclude以防切回分支时误纳入。

最终gNB日志已知提示计数：{"Invalid timing advance offset": 37, "optional receiver absent": 1, "CUDA Error": 0, "PRACH list full": 0}。可选receiver未加载符合本次阶段范围；未声称神经receiver通过。Timing advance警告仍保留，10次注册/数据成功不等同无告警或长期时序完全验收。

未验收：TCP/UDP双向吞吐与retransmissions、连续30分钟在线、10次真实物理冷启动、神经receiver/demapper、Sionna RT/GUI/实时ZMQ CIR、复杂研究信道/MPS模式。最终验证的是本次适配的RK v2.4原生profile及CUDA LDPC＋单位CIR，不能外推为所有RK插件/其它容器版本均通过。
