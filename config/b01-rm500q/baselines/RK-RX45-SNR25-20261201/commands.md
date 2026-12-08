# RK-RX45-SNR25-20261201 启动与关闭

固定无线参数：n78 / 3.600GHz / 40MHz / 106PRB，7DL+S+2UL，实际RX45dB、TX69.75dB，PUSCH目标25dB、PUCCH目标20dB。

按下面的代码块分别运行。GUI和iperf服务端分别占用一个终端。

## 终端1：从已停止状态启动gNB和Quectel UE

```bash
cd /home/nyu/Sionna_RK_workspace/sionna-rk
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
```

`--stats`不写增益/目标参数时也默认采用45/25dB。已有同配置在线链路可直接继续使用。

## 终端2：启动带噪声GUI并自动发送CIR

```bash
cd /home/nyu/Sionna_RK_workspace/sionna-rk
config/b01-rm500q/gui --with-noise --send-cir
```

窗口就绪后自动播放并发送多径CIR，噪声参数完整透传。初始SNR offset为−50dB、Max noise std为−4dB；它们是GUI信道参数，与gNB的PUSCH功控目标25dB分别配置。

## 终端3：启动iperf服务端

已有5203服务端时继续复用。

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

## 终端4：手动测UL

```bash
cd /home/nyu/Sionna_RK_workspace/sionna-rk
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```

重连UE后重新读取UE_IP。测试完成后再测DL：

```bash
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

## 查看与核验

```bash
config/b01-rm500q/run status
config/b01-rm500q/run verify --stats
python3 config/b01-rm500q/tools/mps_runtime.py status
```

## 恢复单位CIR、零附加噪声对照

先关闭GUI或暂停自动发送，再执行：

```bash
.venv/bin/python config/b01-rm500q/tools/cir_control.py unit
```

24.5Mbit/s的UL验收属于此单位CIR对照，带噪GUI的吞吐和长期稳定性仍待验证。关闭GUI本身会保留最后一组CIR及噪声设置。

## 完整关闭实验

服务端终端按Ctrl+C；随后执行：

```bash
config/b01-rm500q/run stop
config/b01-rm500q/run status
```

停止入口同时清理本profile的GUI/中继、QMI、UE射频、gNB、RIC/xApp、MPS及九个核心网服务，保留数据库卷和凭据。冻结Native B01位于 `/home/nyu/OAI_B210_RM500Q_Baseline`。
