# B01 profile gNB Quectel and GUI CIR commands

The fixed radio baseline is **RK-RX45-SNR25-20261201**, with actual RX gain 45 dB and PUSCH target 25 dB. The normal workflow uses a noisy GUI with automatic CIR updates. Check `run status` for the actual runtime state. `--stats` defaults to this operating point, RK timing, CPU placement, and private MPS. See [B01_realtime_MPS.md](B01_realtime_MPS.md) and the original E2 acceptance in [B01_xapp_stats.md](B01_xapp_stats.md).

On the original machine, start each terminal in:

```bash
cd /home/nyu/Sionna_RK_workspace
```

On another machine, use the root of your deployment checkout instead.

## 1. Start the core and a gNB that accepts GUI CIR

```bash
config/b01-rm500q/run core-start --stats
config/b01-rm500q/run gnb-start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25
```

`--stats` starts and verifies the profile's private MPS instance under the same UID, followed by native FlexRIC RIC, the E2-enabled gNB, and a read-only MAC statistics xApp. The current configuration is `gnb.rt.rx45.snr25.conf`, retaining `sl_ahead=8`, `min_rxtxtime=8`, and CPU placement, with RX45/PUSCH25 relative to B01. Original configurations and builds remain separate. The gNB runs in the background; startup waits for NGSetupResponse, actual RF readbacks, CUDA LDPC initialization, real RX/TX CIR calls, and verified gNB membership in MPS. `live-cir` seeds native port 5555 with a unit tap and zero added noise before switching to noisy multipath after GUI readiness.

The setup retains 3.600 GHz, n78, 40 MHz, 106 PRBs, 7DL+S+2UL, `-E --continuous-tx`, stock UHD 4.6, 46.08 MS/s, FFT1536, TX69.75/RX45, and the existing physical attenuation. Do not run the legacy B200/24PRB scripts or another core/gNB concurrently.

## 2. Enable the Quectel UE and establish its data session

```bash
config/b01-rm500q/run register
config/b01-rm500q/run connect
config/b01-rm500q/run ping --count 20
config/b01-rm500q/run status
```

`register` moves the correctly configured RM500Q-GL from CFUN0 to CFUN1 and checks SIM readiness, actual SIM identity, ROW/AutoSel0, n78 capability, and the full cell lock. It retains the existing MBN without reloading or flashing firmware. `connect` dynamically discovers the QMI controller and interface, records this profile's CID/handle and assigned IPv4 address, and adds only a test-peer /32 route. It does not change host default routing or DNS.

Steps 1 and 2 can be combined:

```bash
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
```

## 3. Start the GUI in a local desktop terminal

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/gui --with-noise --send-cir
```

This enables GUI noise and automatically starts playback/CIR transmission after readiness. For a paused, zero-added-noise reference, use:

```bash
config/b01-rm500q/gui
```

`--with-noise` forwards the GUI noise parameters unchanged, enabling the `SNR offset (dB)` and `Max noise std (dB)` controls. Their current initial values are -50 and -4. The window displays `GUI noise enabled`. Without `--with-noise`, the launcher uses zero added noise. Both modes retain MPS and CPU placement. Noise reaches the gNB only after the GUI sends a CIR update.

The launcher verifies that the gNB belongs to this profile's MPS instance, then joins the GUI to the same server. The GUI uses CPUs 10-12, normal scheduling, an MPS cap of 20%, and lower client priority. The preceding `run` commands start gNB, core, RIC, and xApp. Scene display uses rasterization at 20 FPS, while CIR computation uses GPU ray tracing. GUI initialization computes one CIR even when playback remains paused, making manual transmission available.

The channel-control path is `GUI -> 127.0.0.1:5556 relay -> 127.0.0.1:5555 native gNB cir_zmq`. Statistics follow a separate path: `gNB E2 -> FlexRIC -> xApp -> 127.0.0.1:5558 -> GUI`. Default plots show DL/UL MCS, BLER, DRB rate, and UL PUSCH SNR; PRB plotting was removed as requested. The DRB rate axis starts at 0-100 Mbit/s and expands with measured peaks, adding 15% headroom and rounding upward to 10 Mbit/s. Its limits refresh every frame, fixing the original plotting library's stale initial 0-1 limits while retaining horizontal zoom/pan. All statistics come from E2, with no Quectel telemetry. Current MAC-SM has no direct SINR field, so SINR is omitted. PUSCH SNR has an UL curve only.

The right side contains one column with CIR and four statistics plots, separated by 10 logical pixels. Width is about 46% of the viewport, capped at 600 logical pixels; available height is shared among plots, with fonts at about 80% size. Each plot is approximately 485x194 in a 1054x1000 viewport or 600x196 in a 1920x1010 viewport. This reduces large gaps and bottom clipping. `UL SNR (dB)` denotes E2 PUSCH SNR. Missing UEs, stale E2 data, or interrupted streams leave empty axes with status text; fresh data restores curves. Old or fabricated zero values are not presented as live measurements.

Without options, GUI animation and automatic CIR sending start paused. The normal command enables them with `--send-cir`. For manual control, expand **Channel emulator**:

1. Select **Request config** if needed. Expect FFT1536, SCS30000, frequency3600000000, 14 symbols, and 48 taps.
2. Once scene/path computation finishes, select **Send CIR** for one update. The terminal should print `Received CIR acknowledgment from channel emulator server.` and the relay should report `ack=True`.
3. For continuous updates, enable **Send CIRs to channel emulator**, then select **Play** or move the UE. The current minimum update interval is 0.5 seconds.

In default mode, the relay retains GUI taps, norms, and delay indices and fixes added noise to zero. With `--with-noise`, it forwards noise parameters unchanged. The ray-traced CIR retains RK's normalization semantics, including multipath, phase, and time variation; it is not the unit-channel reference. The profile's standard API adapter fixes the GUI RT scene frequency at 3.600 GHz without modifying the installed GUI package. FFT1536 times SCS30 kHz gives the CIR sample rate of 46.08 MS/s.

## 4. Inspect restore the unit channel and stop

```bash
# Query the actual gNB ZMQ configuration only.
.venv/bin/python config/b01-rm500q/tools/cir_control.py config

# Check radio connectivity during GUI CIR updates; use the interface
# discovered by status/QMI rather than assuming its name.
config/b01-rm500q/run ping --count 20

# Pause automatic updates or close the GUI before restoring unit CIR.
.venv/bin/python config/b01-rm500q/tools/cir_control.py unit

# Check RF, loaded libraries, registration, and data; sends three bound pings.
config/b01-rm500q/run verify --stats

# Read one fresh E2 statistics sample without generating test traffic.
.venv/bin/python config/b01-rm500q/tools/stats_snapshot.py
```

Closing the GUI or pressing Ctrl+C in its terminal stops only that GUI/relay session. The gNB retains the latest received CIR; unit CIR is not restored automatically. For complete shutdown, close the GUI and run:

```bash
config/b01-rm500q/run stop
config/b01-rm500q/run status
```

To return to the accepted file-based unit-CIR path, stop first, then use `run start --stage unit-cir --count 20`. File mode does not accept live GUI CIR updates.

## Validation scope

At RX45/PUSCH25, the unit-CIR, zero-added-noise reference passed 20/20 pings and a manual UL receiver test at 24.5 Mbit/s. MCS averaged 16.6 and reached 19; first-transmission BLER averaged about 9.4%. Evidence is in `config/b01-rm500q/baselines/RK-RX45-SNR25-20261201/`. The noisy GUI changes channel conditions, so 24.5 Mbit/s is not noisy-GUI throughput acceptance. Long-duration timing stability remains unverified.

The earlier `unit-cir` path retains its 10/10 real-hardware registration acceptance. Initial `live-cir --stats` validation covered B210/Quectel attachment, 20/20 radio pings, short TCP in both directions, and 216 real GUI subscriber/history samples; it did not automatically open a GUI window. Historical local evidence is in `config/b01-rm500q/validation/e2-stats/`.

After the realtime fixes, a real GUI computed and sent 69 ray-traced CIR updates during a 45-second run, with 69/69 ACKs, 70/70 radio pings, and no new UHD late/underflow, RX overflow, or UL failure events. The gNB and GUI shared the same private MPS server. The CPU CIR loader's parsing under lock and shared read buffer were fixed. The validation GUI was closed afterward and unit CIR restored. See local `validation/rt-mps/` and [B01_realtime_MPS.md](B01_realtime_MPS.md). This establishes short connectivity/timing validation, not sustained throughput or CIR/SINR calibration. High UL first-transmission BLER in the CUDA LDPC path remains unresolved.

GUI relay journals stay in private `logs/gui-cir-*`. gNB, AT, QMI logs, and credentials retain their profile permissions. The original RK changes and independently frozen Native B01 records remain preserved; English translations of workspace documents are tracked separately from radio changes.

## DL iperf

Keep `gui --with-noise --send-cir` running. Start the server in another terminal:

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

In a third terminal at the workspace root, read the current UE address and run 30 seconds of DL TCP:

```bash
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

`-R` makes ext-DN send to the UE. Observe DL DRB rate, MCS, and BLER in the GUI. DRB rate and iperf application throughput measure different layers.

After DL finishes, use the same server for UL:

```bash
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```
