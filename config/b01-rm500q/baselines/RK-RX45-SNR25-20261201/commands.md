# RK-RX45-SNR25-20261201 startup and shutdown snapshot

This is the English translation of the December 1 command snapshot. It retains the historical nested-checkout paths. For the current workspace and separate-venv workflow, use the root [operation manual](../../../../docs/OPERATION_MANUAL.md).

Fixed radio settings: n78 /3.600 GHz /40 MHz /106 PRBs,7DL+S+2UL, actual RX45 dB and TX69.75 dB, PUSCH target25 dB, and PUCCH target20 dB.

Run the command blocks separately. Keep the GUI and iperf server in separate terminals.

## Terminal 1 start the gNB and Quectel UE from a stopped state

```bash
cd /home/nyu/Sionna_RK_workspace/sionna-rk
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
```

Omitting gain/target options with `--stats` also defaults to 45/25 dB. An already-running link with these settings can continue to be used.

## Terminal 2 start the noisy GUI and automatic CIR updates

```bash
cd /home/nyu/Sionna_RK_workspace/sionna-rk
config/b01-rm500q/gui --with-noise --send-cir
```

Once the window is ready, it automatically plays and sends multipath CIR, forwarding noise parameters unchanged. Initial SNR offset is-50 dB and Max noise std is-4 dB. These GUI channel parameters are configured separately from the gNB PUSCH power-control target of 25 dB.

## Terminal 3 start the iperf server

Reuse an existing server on port 5203 when available.

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

## Terminal 4 run a manual UL test

```bash
cd /home/nyu/Sionna_RK_workspace/sionna-rk
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```

Read `UE_IP` again after reconnecting the UE. After UL completes, run DL:

```bash
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

## Inspect and verify

```bash
config/b01-rm500q/run status
config/b01-rm500q/run verify --stats
python3 config/b01-rm500q/tools/mps_runtime.py status
```

## Restore the unit CIR reference with zero added noise

Close the GUI or pause automatic sending before running:

```bash
.venv/bin/python config/b01-rm500q/tools/cir_control.py unit
```

The24.5 Mbit/s UL acceptance belongs to this unit-CIR reference. Noisy-GUI throughput and long-term stability remain unverified. Closing the GUI alone retains the latest CIR and noise settings.

## Shut down the experiment completely

Press Ctrl+C in the server terminal, then run:

```bash
config/b01-rm500q/run stop
config/b01-rm500q/run status
```

Stop cleans this profile's GUI/relay, QMI, UE RF, gNB, RIC/xApp, MPS, and nine core services, retaining database volumes and credentials. Frozen Native B01 is at `/home/nyu/OAI_B210_RM500Q_Baseline` on the original machine.
