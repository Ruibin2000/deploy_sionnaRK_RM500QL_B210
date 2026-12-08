# RK-RX45-SNR25-20261201

2026-12-01由用户指定固定的RK工作基线。Native B01继续独立冻结。

当前无线参数为RX45dB、TX69.75dB、PUSCH目标25dB、PUCCH目标20dB、P0−90dBm，n78/3.600GHz/40MHz/106PRB，7DL+S+2UL。OAI2.4.0、stock UHD4.6、CUDA13.0、E2/FlexRIC/xApp及私有MPS保持现有锁定构建。

`manifest.json`冻结关键配置、软件锁和补丁，另记录启动工具的源码hash。选择45/25工作点时，启动/verify会核验关键文件。`gnb.conf`是实际工作配置的冻结副本；`acceptance.json`保存20/20ping及用户手动UL24.5Mbit/s的证据和验收范围。

默认带噪GUI流程：先用单位CIR接入，再在另一桌面终端运行 `config/b01-rm500q/gui --with-noise --send-cir`。GUI就绪后自动发送带噪多径。24.5Mbit/s属于单位CIR、零附加噪声对照，不能作为带噪GUI性能验收。

启动指令见工作区 `cmd_2.md`、本目录版本化副本 `commands.md` 和 `docs/B01_GUI_commands.md`。省略增益/目标的 `--stats`新启动默认45/25；历史对照可显式选择参数，管理命令按实际进程记录识别配置。固定基线时最后检查到实验已正常停止，本次离线核验未重新启动射频；历史在线验收与当前运行状态分别记录。
