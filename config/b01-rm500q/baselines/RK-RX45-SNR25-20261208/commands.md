# B210 and Quectel Operation Manual

[Repository overview](README.md) · [Deployment details](../../../../config/b01-rm500q/README.md) · [Realtime and MPS](../../../../docs/B01_realtime_MPS.md) · [E2 statistics](../../../../docs/B01_xapp_stats.md)

The deployment workspace is the working directory. On the original Spark it is `/home/nyu/Sionna_RK_workspace`; on another Spark use your clone directory. The December 8 workspace refactor preserves the December 1 radio settings and acceptance record. Official source code is fetched separately and pinned in `references.lock.json`.

## First deployment on another Spark

```bash
git clone https://github.com/Ruibin2000/Sionna_RK_workspace.git
cd Sionna_RK_workspace
./scripts/rk setup --plan
./scripts/rk setup --init-local
```

Fill `config/b01-rm500q/secrets/sim_credentials.env` and `rf_safety.json` locally. They are ignored by Git. Keep these files private and retain mode 0600. Record your B210 serial and actual RF arrangement in the latter file.

```bash
./scripts/rk setup --install-system-deps --usrp-serial YOUR_B210_SERIAL
./scripts/rk provision
./scripts/rk start
```

Setup builds software without starting RF; provisioning initializes the new host's core using its local credentials. Do not run new-host provisioning against the original frozen B01. This fresh-host path still needs end-to-end validation on a second Spark. Subsequent operation uses the commands below, from your clone directory.

## Short commands

```bash
cd /home/nyu/Sionna_RK_workspace
./scripts/rk start
```

In another desktop terminal, run `cd /home/nyu/Sionna_RK_workspace` followed by `./scripts/rk gui`. This starts the GUI with noise and automatic CIR updates. Management commands are `./scripts/rk status`, `./scripts/rk verify`, and `./scripts/rk stop`. After closing or pausing the GUI, `./scripts/rk cir-unit` restores unit CIR with zero added noise.

The original commands below remain available. The short commands invoke those same entry points.

Fixed radio settings: n78 / 3.600 GHz / 40 MHz / 106 PRBs, 7DL+S+2UL, actual RX gain 45 dB, actual TX gain 69.75 dB, PUSCH target SNR 25 dB, and PUCCH target SNR 20 dB.

Run the command blocks separately as described below. Keep the GUI and iperf server in separate terminals.

## Terminal 1: Start the gNB and Quectel UE from a stopped state

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
```

With `--stats`, omitting the gain and target options also selects RX45/PUSCH25 by default. If the link is already running with these settings, continue using it.

## Terminal 2: Start the GUI with noise and automatic CIR updates

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/gui --with-noise --send-cir
```

Once the window is ready, animation and multipath CIR updates start automatically, with the GUI noise parameters forwarded unchanged. The initial SNR offset is -50 dB and Max noise std is -4 dB. These GUI channel settings are configured separately from the gNB's 25 dB PUSCH power control target.

## Terminal 3: Start the iperf server

Reuse the existing server if one is already listening on port 5203.

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

## Terminal 4: Run a manual UL test

```bash
cd /home/nyu/Sionna_RK_workspace
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```

Read UE_IP again after reconnecting the UE. Once the UL test finishes, run the DL test:

```bash
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

## Check status and verify the link

```bash
config/b01-rm500q/run status
config/b01-rm500q/run verify --stats
python3 config/b01-rm500q/tools/mps_runtime.py status
```

## Restore the unit CIR reference with zero added noise

Close the GUI or pause automatic CIR updates before running:

```bash
.venv/bin/python config/b01-rm500q/tools/cir_control.py unit
```

The measured UL throughput of 24.5 Mbit/s was obtained with this unit CIR reference. Throughput and long-term stability with the noisy GUI still require validation. Closing the GUI alone leaves the last CIR and noise settings active.

## Shut down the experiment completely

Press Ctrl+C in the iperf server terminal, then run:

```bash
config/b01-rm500q/run stop
config/b01-rm500q/run status
```

The stop command shuts down this profile's GUI and relay, QMI session, UE radio, gNB, RIC/xApp, MPS, and all nine core services. Database volumes and credentials are preserved. The frozen Native B01 baseline is located at `/home/nyu/OAI_B210_RM500Q_Baseline`.
