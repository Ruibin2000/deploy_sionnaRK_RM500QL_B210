# B01 to RK parameter alignment

Historical snapshot: December 1, 2026, America/New_York. Original branch: `migration/b01-rm500q-20261201`.

Following the requirement to match B01 software, including UHD, the final implementation used a native aarch64 build: **B01 OAI v2.4.0 with ported official RK interfaces/plugins and stock UHD 4.6**. Cached UHD 4.8 images did not start this experiment. The native B01 gNB was never launched for RK validation; all RK results came from the separately compiled profile gNB.

## Software and execution paths

| Item | B01 | Final RK deployment in this snapshot | Version details and evidence |
|---|---|---|---|
| OAI base | v2.4.0 / `91e7030cf8adefce502f0701fb7aaa1d512379df` | Independent archive of the same commit plus RK interface adaptations | `patches/oai-v2.4-rk.patch`; this is an adapted build rather than unmodified native B01 |
| RK | Not used | Plugin source recorded as 1.3.2 / `37ef3311e9a6ccb5f1ecd4df2cba970917539a86` | Original RK OAI was `207aac94...`; all 39 staged OAI changes matched official patch reconstruction file by file and were retained without reset |
| UHD | Stock `4.6.0.0+ds1-5.1ubuntu0.24.04.1` | Same system headers, library, and FPGA images | `build.sh` pins include and library paths; verified through ELF NEEDED, actual maps, and RF readbacks |
| Build tools | GCC13.3 / CMake3.28.3 / Ninja1.11.1 | Same host tools | System toolchain unchanged |
| ASN1C | `940dd5fa...` | Same private compiler, reused read-only | Explicit path in `build.sh` |
| SIMDe | `c7f26b73...` | Same headers, reused read-only | Explicit include path in `build.sh` |
| OS/kernel | Ubuntu24.04.5 / 7.0.0-1025-nvidia | Same host | No kernel, IRQ, or global-library changes |
| GPU | Not used | GB10 / driver580.178.04; nvcc13.0.88 | B01 has no CUDA dependency; GPU support is an RK-specific addition, not a shared B01 CUDA version |
| CUDA runtime | None | Pinned13.0.96; dynamic LDPC, static CIR | RUNPATH selects the installed private SDK; runtime maps/API checked without changing global CUDA links |
| gNB container | None | None; new native RK executable | Compose only reuses/checks B01 core; the legacy mini-core, software UE, and container RIC/xApp are not run |
| Scheduling | `cap_sys_nice,cap_ipc_lock=ep` | Same file capabilities; L1/RU RR97 | Legacy cpuset/thread-pool/host timing-driver mounts are not reused |
| UHD TX thread | Native B01 default behavior | Same v2.4 driver source, without the old affinity patch | No `--usrp-tx-thread-config` or `OAI_USRP_TX_THREAD_CPU` override |

## RF runtime contract

Carrier center is 3600000000 Hz, carrier ARFCN640000; SSB is 3599040000 Hz / ARFCN639936 / GSCN7915; Point A is 3580920000 Hz / ARFCN638728. These were checked separately. The radio uses40 MHz,106 PRBs,30 kHz SCS, `-E --continuous-tx`, FFT1536, CP108/132,46.08 MS/s, and MCR46.08 MHz. Actual UHD TX/RX gains in this initial snapshot were69.75/58 dB, with default antenna readbacks TX/RX and RX2. Each original nominal40 dB physical attenuation branch remained; TX gain was not increased or attenuation reduced. Other normal antennas were present, so the topology was not described as fully shielded or purely conducted. Nominal loss and pMax were not treated as measured hardware power limits.

## Complete gNB parameter mapping

The new `gnb.conf` was byte-identical to frozen B01, SHA256 `a23183215bd35dfd07ea8613bb80f388e595be0a75da6188296ddaa8384ab501`. Historical comments were not used to determine numerical values. The old effective Compose was resolved from `config/common` and `.env.quectel-cpu`; only nonsecret gNB fields were saved in local `results/old-compose-gnb.redacted.json`. Old argv lacked `-E`, selected24 PRBs, CIR options, a15-18 thread pool, and container addresses192.168.71.140/73.140. Final argv bypassed that entrypoint/environment expansion.

| Parameter | Frozen B01 / new RK profile | Legacy B200 effective configuration | Location and validation |
|---|---|---|---|
| `gNB_ID` | `0xe00` | `0xe00` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `gNB_name` | `"gNB-OAI"` | `"gNB-oai"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `tracking_area_code` | `7` | `7` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `plmn_list` | `({ mcc = 001; mnc = 01; mnc_length = 2; snssaiList = ({ sst = 1; }) })` | `({ mcc = 1; mnc = 1; mnc_length = 2; snssaiList = ({ sst = 1, sd = 0xffffff }) })` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nr_cellid` | `12345678L` | `12345678L` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `physCellId` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `absoluteFrequencySSB` | `639936` | `640320` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dl_frequencyBand` | `78` | `78` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dl_absoluteFrequencyPointA` | `638728` | `640032` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dl_offstToCarrier` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dl_subcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dl_carrierBandwidth` | `106` | `24` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `initialDLBWPlocationAndBandwidth` | `28875` | `6325` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `initialDLBWPsubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `initialDLBWPcontrolResourceSetZero` | `12` | `2` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `initialDLBWPsearchSpaceZero` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ul_frequencyBand` | `78` | `78` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ul_offstToCarrier` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ul_subcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ul_carrierBandwidth` | `106` | `24` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `pMax` | `20` | `20` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `initialULBWPlocationAndBandwidth` | `28875` | `6325` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `initialULBWPsubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `prach_ConfigurationIndex` | `98` | `98` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `prach_msg1_FDM` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `prach_msg1_FrequencyStart` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `zeroCorrelationZoneConfig` | `13` | `15` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `preambleReceivedTargetPower` | `-96` | `-90` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `preambleTransMax` | `6` | `6` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `powerRampingStep` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ssb_perRACH_OccasionAndCB_PreamblesPerSSB_PR` | `4` | `4` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ssb_perRACH_OccasionAndCB_PreamblesPerSSB` | `14` | `14` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ra_ContentionResolutionTimer` | `7` | `4` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `rsrp_ThresholdSSB` | `19` | `19` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `prach_RootSequenceIndex_PR` | `2` | `2` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `prach_RootSequenceIndex` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `msg1_SubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `restrictedSetConfig` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `msg3_DeltaPreamble` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `p0_NominalWithGrant` | `-90` | `-90` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `pucchGroupHopping` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `hoppingId` | `40` | `40` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `p0_nominal` | `-90` | `-90` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ssb_PositionsInBurst_Bitmap` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ssb_periodicityServingCell` | `2` | `2` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dmrs_TypeA_Position` | `0` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `referenceSubcarrierSpacing` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `dl_UL_TransmissionPeriodicity` | `6` | `6` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nrofDownlinkSlots` | `7` | `7` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nrofDownlinkSymbols` | `6` | `6` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nrofUplinkSlots` | `2` | `2` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nrofUplinkSymbols` | `4` | `0` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ssPBCH_BlockPower` | `-25` | `-25` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `do_CSIRS` | `1` | `not set` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `do_SRS` | `1` | `not set` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `SCTP_INSTREAMS` | `2` | `2` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `SCTP_OUTSTREAMS` | `2` | `2` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `amf_ip_address` | `({ ipv4 = "192.168.79.132"; })` | `({ ipv4 = "192.168.71.132"; })` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `GNB_IPV4_ADDRESS_FOR_NG_AMF` | `"192.168.79.129/26"` | `"192.168.71.140"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `GNB_IPV4_ADDRESS_FOR_NGU` | `"192.168.79.129/26"` | `"192.168.71.140"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `GNB_PORT_FOR_S1U` | `2152` | `2152` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `pusch_TargetSNRx10` | `150` | `200` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `pucch_TargetSNRx10` | `200` | `200` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `prach_dtx_threshold` | `120` | `150` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `pucch0_dtx_threshold` | `100` | `150` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ofdm_offset_divisor` | `8` | `8` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `local_rf` | `"yes"` | `"yes"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nb_tx` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `nb_rx` | `1` | `1` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `att_tx` | `20` | `20` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `att_rx` | `12` | `17` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `bands` | `[78]` | `[78]` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `max_pdschReferenceSignalPower` | `-27` | `-27` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `max_rxgain` | `114` | `114` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `sdr_addrs` | `"type=b200,serial=328B021"` | `not set` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `tx_subdev` | `"A:A"` | `"A:A"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `rx_subdev` | `"A:A"` | `"A:A"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `clock_src` | `"internal"` | `"internal"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `time_src` | `"internal"` | `not set` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `ciphering_algorithms` | `( "nea0" )` | `( "nea0" )` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `integrity_algorithms` | `( "nia2", "nia0" )` | `( "nia2", "nia0" )` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `drb_ciphering` | `"yes"` | `"yes"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |
| `drb_integrity` | `"no"` | `"no"` | `config/b01-rm500q/gnb.conf`; byte hash plus runtime readback/attachment |

## Core SIM modem and data path

| Item | Effective B01/final-RK contract | Legacy RK differences and verification |
|---|---|---|
| Nine services/versions | MySQL, NRF, AMF, SMF, UPF, UDR, UDM, AUSF, ext-DN; NF2.2.0 ARM64; image IDs checked against digests | Legacy mini-core2.1.10 was not started; `images.lock.json` and existing-container inspection |
| Network | Project `oai-b210-rm500q`, bridge `oai-b210-core`,192.168.79.128/26, host .129 | Old71/72/73 subnets are not mixed in; native gNB uses host bridge .129 |
| NF addresses | NRF .130, MySQL .131, AMF .132, SMF .133, UPF .134, ext-DN .135, UDR .136, UDM .137, AUSF .138 | Existing containers/named volumes reused without recreation or SQL reinitialization |
| SBI/discovery | HTTP2:8080/v1, NRF registration enabled, NSSF disabled, AMF simple=false / SMF selection=true | Legacy HTTP1:80/register_nf=false mini-core scenario unused |
| Subscription/slice | Existing SIM/IMSI/K/OPC, MILENAGE/5G_AKA/AMF8000, SST1, no SD; existing SQN retained | Read private mode 0600 files; fresh AUSF/AMF evidence per cycle; no provisioning/reset SQL |
| DNN/QoS | oai, IPv4, pool12.79.0.0/24, MTU1500,5QI9, UL/DL20 Mbps, ARP15/SSC1 | Public core-template hash matched and existing database was reused; legacy FFFFFF/12.1.1/200-400 Mbps settings were not copied |
| Security algorithms | gNB nea0, nia2/nia0, DRB cipher=yes/integrity=no; AMF NIA2/NIA1, NEA2/NEA1/NEA0 | Original core configuration reused; SIM and keys unchanged |
| UPF | SNAT enabled, BPF disabled, n3/n4/n6=eth0, tun0=12.79.0.1/24 | ext-DN return route12.79.0.0/24 via192.168.79.134; route snapshots retained |
| DNS | UE DNS1.1.1.1 /8.8.8.8 | Host DNS/default route unchanged |
| Modem | RM500Q-GL / RM500QGLABR13A03M4G; ROW selected/active, AutoSel0, NR5G/n78/disable_mode0 | Full AT audit; already-correct state retained without MBN reload, firmware flashing, or physical cold start |
| PDP/cell lock | Single CID1 IP/oai; PCI0/639936/30/78; save_ctrl0,0 | Full target fields read back each cycle; CFUN cycles are not complete power cycles |
| QMI | Dynamic USB parent/if02/controller discovery, qmi_wwan/raw-IP, aggregation disabled | Exclusive direct stock qmicli; separate profile CID/handle, without reading/writing B01 session state |
| Data route | Actual QMI-assigned UE/32; only peer192.168.79.135/32 routed over modem; interface-bound ping | Route device, USB parent, and driver checked; peer is nonlocal; host bridge was not substituted for radio |
| CIR | 1+0j, delay0, norm1, sigma0/0,14 symbols/slot | Real CUDA-library offline sample/circular-boundary tests; online RX/TX calls and maps; no extra40 dB digital loss |

## Version adaptation boundaries

Applying `git apply --reject` to the independent v2.4 tree exposed structural/context conflicts in seven files; these were adapted in the new directory. Changes covered plugin switches, thread initialization, LDPC interfaces/segment builds, per-thread gNB symbol defaults, and cleanup entry points. Whitespace-only changes were not ported. The newer OAI PRACH-list patch that reuses the oldest entry does not fit v2.4 structures, so B01 PRACH was retained without detector/algorithm changes. Optional generated MIB/SIB1 XER output and first-real-GPU-call logs collect evidence without changing coded results, IQ values, or scheduling settings.

Original logs remain in the profile private `logs/`; stage-specific redacted evidence is in local `results/`. See [B01_migration_report.md](B01_migration_report.md) for final tests, exact values, and acceptance limits.
