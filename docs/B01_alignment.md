# B01 → RK 参数对齐

日期：2026-12-01，America/New_York。分支：`migration/b01-rm500q-20261201`。

用户补充要求“软件 UHD 等完全参照 B01”后，最终路径改为原生 aarch64 构建：**B01 OAI v2.4.0 + RK 官方接口/插件补丁适配 + stock UHD 4.6**。未使用缓存 UHD 4.8 镜像启动本实验。B01 原生 gNB 从未启动。所有 RK 结果来自本 profile 新编译的 gNB。

## 软件与执行路径

| 项目 | B01 | 本次最终 RK | 版本特有 / 证据 |
|---|---|---|---|
| OAI 基础 | v2.4.0 / `91e7030cf8adefce502f0701fb7aaa1d512379df` | 同一提交的独立 archive，加 RK 接口适配 | `patches/oai-v2.4-rk.patch`；不是未修改的 native B01 |
| RK | 不使用 | 1.3.2 / `37ef3311e9a6ccb5f1ecd4df2cba970917539a86` 的插件源码 | 原 RK OAI 是 `207aac94…`；现有 39 项 staged OAI 变更均与官方 patch 重建结果逐文件一致，未 reset |
| UHD | stock `4.6.0.0+ds1-5.1ubuntu0.24.04.1` | 同一系统头文件、库、FPGA images | `build.sh` 同时固定 include 与 library；ELF NEEDED + 实际 maps + RF 读回 |
| 编译工具 | GCC13.3 / CMake3.28.3 / Ninja1.11.1 | 同宿主工具 | 没有更换系统工具链 |
| ASN1C | `940dd5fa…` | 只读复用同一私有编译器 | `build.sh` 明确路径 |
| SIMDe | `c7f26b73…` | 只读复用同一头文件 | `build.sh` 明确 include |
| 系统/kernel | Ubuntu24.04.5 / 7.0.0-1025-nvidia | 同宿主 | 没有内核/IRQ/全局库调整 |
| GPU | 不使用 | GB10 / driver580.178.04；CUDA nvcc13.0.88 | B01 无对应 CUDA 依赖；这是 RK 必需新增依赖，不能称“与 B01 CUDA 相同” |
| CUDA runtime | 无 | 固定13.0.96；LDPC 动态，CIR 静态 | RUNPATH 固定私有已安装 SDK；runtime maps/API 验证，未改变全局 CUDA 链接 |
| gNB 容器 | 无 | 无：原生新 RK executable | Compose 只用于复用/检查 B01 core；不运行旧 mini core、软件 UE、RIC/xApp |
| 调度 | cap_sys_nice,cap_ipc_lock=ep | 同两项文件能力；L1/RU RR97 | 不沿用旧 cpuset/thread-pool/host timing-driver 挂载 |
| UHD TX thread | 原生 B01 默认语义 | 同一 v2.4 驱动源码；不启用旧 affinity 补丁 | 没有 `--usrp-tx-thread-config` 或 `OAI_USRP_TX_THREAD_CPU` 覆盖 |

## RF 运行契约

载波中心 3600000000 Hz，carrier ARFCN640000；SSB3599040000 Hz / ARFCN639936 / GSCN7915；Point A3580920000 Hz / ARFCN638728，三者分别核对。40 MHz、106 PRB、30 kHz SCS；`-E --continuous-tx`，FFT1536、CP108/132、46.08 MS/s、MCR46.08 MHz。实际 UHD TX69.75 dB / RX58 dB，TX/RX 与 RX2 默认天线读回。每支路原有标称40 dB物理衰减保留；未增加 TX gain 或减少衰减。拓扑有其它正常天线，不能称完全屏蔽/纯传导；未把标称损耗或 pMax 当作实测硬件功率界限。

## gNB 全参数映射

新 `gnb.conf` 与冻结文件逐字一致，SHA256 `a23183215bd35dfd07ea8613bb80f388e595be0a75da6188296ddaa8384ab501`。历史注释不参与数值判定。旧有效 Compose 已按 `config/common` 工作目录和 `.env.quectel-cpu` 解析，仅保存非秘密 gNB 字段到 `results/old-compose-gnb.redacted.json`。旧 argv 没有 `-E`，使用24 PRB配置、CIR与15–18线程池、容器地址192.168.71.140/73.140；最终 argv 不再经过该 entrypoint/env 展开。

| 参数 | 冻结 B01 = 新 RK profile | 旧 b200 有效配置文件 | 修改位置 / 验证 |
|---|---|---|---|
| `gNB_ID` | `0xe00` | `0xe00` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `gNB_name` | `"gNB-OAI"` | `"gNB-oai"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `tracking_area_code` | `7` | `7` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `plmn_list` | `({ mcc = 001; mnc = 01; mnc_length = 2; snssaiList = ({ sst = 1; }) })` | `({ mcc = 1; mnc = 1; mnc_length = 2; snssaiList = ({ sst = 1, sd = 0xffffff }) })` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nr_cellid` | `12345678L` | `12345678L` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `physCellId` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `absoluteFrequencySSB` | `639936` | `640320` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dl_frequencyBand` | `78` | `78` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dl_absoluteFrequencyPointA` | `638728` | `640032` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dl_offstToCarrier` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dl_subcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dl_carrierBandwidth` | `106` | `24` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `initialDLBWPlocationAndBandwidth` | `28875` | `6325` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `initialDLBWPsubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `initialDLBWPcontrolResourceSetZero` | `12` | `2` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `initialDLBWPsearchSpaceZero` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ul_frequencyBand` | `78` | `78` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ul_offstToCarrier` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ul_subcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ul_carrierBandwidth` | `106` | `24` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `pMax` | `20` | `20` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `initialULBWPlocationAndBandwidth` | `28875` | `6325` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `initialULBWPsubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `prach_ConfigurationIndex` | `98` | `98` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `prach_msg1_FDM` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `prach_msg1_FrequencyStart` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `zeroCorrelationZoneConfig` | `13` | `15` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `preambleReceivedTargetPower` | `-96` | `-90` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `preambleTransMax` | `6` | `6` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `powerRampingStep` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ssb_perRACH_OccasionAndCB_PreamblesPerSSB_PR` | `4` | `4` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ssb_perRACH_OccasionAndCB_PreamblesPerSSB` | `14` | `14` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ra_ContentionResolutionTimer` | `7` | `4` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `rsrp_ThresholdSSB` | `19` | `19` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `prach_RootSequenceIndex_PR` | `2` | `2` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `prach_RootSequenceIndex` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `msg1_SubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `restrictedSetConfig` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `msg3_DeltaPreamble` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `p0_NominalWithGrant` | `-90` | `-90` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `pucchGroupHopping` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `hoppingId` | `40` | `40` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `p0_nominal` | `-90` | `-90` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ssb_PositionsInBurst_Bitmap` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ssb_periodicityServingCell` | `2` | `2` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dmrs_TypeA_Position` | `0` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `referenceSubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `dl_UL_TransmissionPeriodicity` | `6` | `6` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nrofDownlinkSlots` | `7` | `7` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nrofDownlinkSymbols` | `6` | `6` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nrofUplinkSlots` | `2` | `2` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nrofUplinkSymbols` | `4` | `0` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ssPBCH_BlockPower` | `-25` | `-25` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `do_CSIRS` | `1` | `未设置` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `do_SRS` | `1` | `未设置` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `SCTP_INSTREAMS` | `2` | `2` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `SCTP_OUTSTREAMS` | `2` | `2` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `amf_ip_address` | `({ ipv4 = "192.168.79.132"; })` | `({ ipv4 = "192.168.71.132"; })` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `GNB_IPV4_ADDRESS_FOR_NG_AMF` | `"192.168.79.129/26"` | `"192.168.71.140"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `GNB_IPV4_ADDRESS_FOR_NGU` | `"192.168.79.129/26"` | `"192.168.71.140"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `GNB_PORT_FOR_S1U` | `2152` | `2152` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `pusch_TargetSNRx10` | `150` | `200` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `pucch_TargetSNRx10` | `200` | `200` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `prach_dtx_threshold` | `120` | `150` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `pucch0_dtx_threshold` | `100` | `150` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ofdm_offset_divisor` | `8` | `8` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `local_rf` | `"yes"` | `"yes"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nb_tx` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `nb_rx` | `1` | `1` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `att_tx` | `20` | `20` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `att_rx` | `12` | `17` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `bands` | `[78]` | `[78]` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `max_pdschReferenceSignalPower` | `-27` | `-27` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `max_rxgain` | `114` | `114` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `sdr_addrs` | `"type=b200,serial=328B021"` | `未设置` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `tx_subdev` | `"A:A"` | `"A:A"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `rx_subdev` | `"A:A"` | `"A:A"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `clock_src` | `"internal"` | `"internal"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `time_src` | `"internal"` | `未设置` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `ciphering_algorithms` | `( "nea0" )` | `( "nea0" )` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `integrity_algorithms` | `( "nia2", "nia0" )` | `( "nia2", "nia0" )` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `drb_ciphering` | `"yes"` | `"yes"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |
| `drb_integrity` | `"no"` | `"no"` | `config/b01-rm500q/gnb.conf`；逐字 hash + 运行读回/接入 |

## Core、SIM、modem、数据路径

| 项目 | B01 与最终 RK 的有效契约 | 旧 RK 差异 / 验证方法 |
|---|---|---|
| 九服务/版本 | MySQL、NRF、AMF、SMF、UPF、UDR、UDM、AUSF、ext-DN；NF2.2.0 arm64，逐 image ID 对照 digest | 旧 mini core2.1.10未启动；`images.lock.json`、现有容器 inspect |
| 网络 | project `oai-b210-rm500q`，bridge `oai-b210-core`，192.168.79.128/26，host .129 | 旧71/72/73网段不混用；原生 gNB实际拥有 host bridge .129 |
| 各 NF 地址 | NRF .130、MySQL .131、AMF .132、SMF .133、UPF .134、ext-DN .135、UDR .136、UDM .137、AUSF .138 | 复用原有容器/命名卷，未 recreate 或重新初始化 SQL |
| SBI/发现 | HTTP2:8080/v1、NRF注册开启、NSSF关闭、AMF simple=false / SMF selection=true | 旧 HTTP1:80/register_nf=false mini 场景未使用 |
| 订阅/切片 | 原 SIM/IMSI/K/OPC，MILENAGE/5G_AKA/AMF8000，SST1，无SD；保留现有SQN | 私有600文件读取；鲜活 AUSF/AMF逐轮证据；不执行 provision/reset SQL |
| DNN/QoS | oai，IPv4，pool12.79.0.0/24，MTU1500，5QI9，UL/DL20Mbps，ARP15/SSC1 | 公共 core 模板 hash 相同，原数据库沿用；不把旧 FFFFFF/12.1.1/200–400Mbps带入 |
| 安全算法 | gNB nea0、nia2/nia0，DRB cipher=yes/integrity=no；AMF NIA2/NIA1、NEA2/NEA1/NEA0 | 原 core配置复用；未改SIM或密钥 |
| UPF | SNAT启用，BPF关闭，n3/n4/n6=eth0，tun0=12.79.0.1/24 | ext-DN回程12.79.0.0/24经192.168.79.134；route快照 |
| DNS | UE DNS1.1.1.1 /8.8.8.8 | 未改宿主 DNS/default route |
| modem | RM500Q-GL / RM500QGLABR13A03M4G；ROW selected/active，AutoSel0，NR5G/n78/disable_mode0 | 完整AT审计；状态已正确，未重新加载MBN、刷机或物理冷启动 |
| PDP/小区锁 | 唯一CID1 IP/oai；PCI0/639936/30/78；save_ctrl0,0 | 每轮读回完整目标字段；CFUN循环不是完全掉电 |
| QMI | 动态 USB parent/if02/控制设备，qmi_wwan/raw-IP，aggregation disabled | 独占direct stock qmicli；独立profile session CID/handle，不读写B01 session文件 |
| 数据路由 | 实际QMI分配UE/32，仅peer192.168.79.135/32经modem，绑定接口ping | route get dev与USB parent、driver核验，peer非本地；不使用宿主bridge路径代替无线 |
| CIR | 1+0j、delay0、norm1、sigma0/0，14符号/slot | 真正CUDA库离线逐样本/环形边界测试；在线RX/TX调用与库映射；未叠加40dB数字损耗 |

## 版本适配边界

`git apply --reject` 到 v2.4 独立副本时出现7个文件的上下文/结构冲突，已在新目录适配。补齐插件开关、thread initialization、LDPC interface与segment构建、gNB每线程符号默认值和清理入口；空白差异不移植。较新 OAI 的 PRACH-list “复用最旧条目”补丁不适用于v2.4结构，因此保留B01的原PRACH实现，未增加 detector/算法修改。另增生成 MIB/SIB1 的可选 XER输出及首次真实 GPU调用日志，仅收集证据，不改变编码结果、IQ数值或调度参数。

所有原始日志在 profile 的私有 `logs/`；分阶段脱敏运行证据在 `results/`。最终测试、准确数值和未验收项目见 `B01_migration_report.md`。
