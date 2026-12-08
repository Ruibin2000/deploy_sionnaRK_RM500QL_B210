# B210 and Quectel operation manual

[Overview](../README.md) · [Installation manual](INSTALLATION_MANUAL.md) · [Deployment profile](../config/b01-rm500q/README.md) · [Realtime and MPS](B01_realtime_MPS.md) · [E2 statistics](B01_xapp_stats.md)

Use this manual after the host dependencies, Python environment, native OAI/RK/FlexRIC artifacts, private SIM configuration, and core have been installed and provisioned. For a fresh Spark or a new Python environment, complete the [installation manual](INSTALLATION_MANUAL.md) first.

The original machine's checkout is `/home/nyu/Sionna_RK_workspace`; use your checkout root elsewhere. Run command blocks from that root. Keep the GUI and iperf server in separate terminals.

## 1. Select an installed environment in every terminal

```bash
cd /home/nyu/Sionna_RK_workspace
export RK_VENV="$PWD/.venv"
source "$RK_VENV/bin/activate"
```

If installation used a separate environment, set `RK_VENV` to that existing directory instead, for example `$PWD/.venvs/rk-validation`. Use the same environment in every terminal. `RK_VENV` selects GUI, E2 xApp, CIR-control, and statistics Python; native gNB/CUDA/FlexRIC binaries remain outside the venv. AT/QMI management uses the stock system tools.

Fixed radio settings:

| Setting | Value |
| --- | --- |
| Carrier | n78 / 3.600 GHz / 40 MHz / 106 PRBs |
| SCS / sample rate | 30 kHz / 46.08 MS/s |
| TDD | 7DL + special + 2UL |
| Actual RX / TX gain | 45 dB / 69.75 dB |
| PUSCH / PUCCH target SNR | 25 dB / 20 dB |

## 2. Inspect the deployment before starting RF

```bash
./scripts/rk status
./scripts/rk check-env --sdk
./scripts/rk verify
```

`status` reports the owned runtime state. Offline `verify` checks files and explicitly reports that live acceptance was not tested; online verification also checks the radio/data path. For an already-running link with the desired profile, continue to the appropriate GUI/traffic step. Start a stopped link with section 3.

An optional GPU smoke check is available while all gNBs are stopped:

```bash
./scripts/rk check-env --sdk --gpu
```

This performs small PyTorch and Mitsuba/Dr.Jit CUDA operations without opening a GUI or starting RF. Stop the experiment before changing Python environments or software files.

## 3. Start Quectel and RK with unit CIR

Keep the GUI closed. In Terminal 1:

```bash
./scripts/rk start --rx-gain-db 45 --pusch-snr-db 25 --count 20
./scripts/rk status
./scripts/rk verify
./scripts/rk python config/b01-rm500q/tools/mps_runtime.py status
./scripts/rk python config/b01-rm500q/tools/cir_control.py config
```

The short `start` command selects `--stats --stage live-cir`. It starts/verifies the private MPS, core, gNB, RIC/xApp, Quectel registration, and QMI data session, then sends 20 modem-bound pings. Before attaching the UE, startup applies **unit CIR with zero added noise**. Keep that reference active for the initial traffic tests.

Check registration/PDU success, 20/20 bound pings, actual RX45/TX69.75, the tuned configuration, native CUDA LDPC/channel-emulator libraries, and gNB MPS membership. The native CIR configuration should report FFT1536, SCS30000, frequency3600000000,14 symbols, and 48 taps. A connected QMI address alone does not prove radio throughput or realtime performance.

Confirm the E2 xApp uses the selected environment:

```bash
./scripts/rk python - <<'PY'
import json
import os
from pathlib import Path
state = json.loads(Path('config/b01-rm500q/logs/e2-services.json').read_text())
python = Path(state['xapp']['argv'][0])
assert python.parent.parent.resolve() == Path(os.environ['RK_VENV']).resolve()
print('E2 xApp interpreter:', python)
PY
```

## 4. Run UL and DL iperf

In Terminal 3, start the server, or reuse one already listening on 5203:

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

Keep the server terminal running. In another terminal, check that port 5203 shows a `LISTEN` entry before starting the client:

```bash
docker exec oai-b210-rm500q-oai-ext-dn-1 ss -ltn 'sport = :5203'
```

In Terminal 4 at the workspace root, read the current UE address with system `python3`. This JSON lookup and the iperf client do not require venv activation. The chained checks prevent iperf from running if address lookup or routing fails:

```bash
UE_IP="$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')" &&
test -n "$UE_IP" &&
ip route get 192.168.79.135 from "$UE_IP" &&
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```

The route must use the Quectel modem interface. After UL finishes, run DL:

```bash
test -n "${UE_IP:-}" &&
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

Read `UE_IP` again after every reconnection. Record receiver throughput and compare with E2 statistics during traffic:

```bash
./scripts/rk python config/b01-rm500q/tools/stats_snapshot.py
```

If a terminal reports `python: command not found`, use the `python3` lookup above; installing a system `python` alias is unnecessary. An empty `UE_IP` causes invalid route/bind arguments. If the address/route is valid but the client cannot connect, verify that the server is still listening on port 5203.

The historical unit-CIR, zero-added-noise UL receiver result was 24.5 Mbit/s over 30 seconds. It is a reference measurement rather than a guaranteed minimum for each run. DRB rate differs from application throughput; MAC BLER is a filtered first-transmission HARQ statistic. Zero TCP retransmissions does not imply zero HARQ retransmissions.

## 5. Run realtime ray-traced CIR without added noise

In Terminal 2, use the terminal prefix from section 1, then:

```bash
config/b01-rm500q/gui --send-cir
```

This runs the GUI and automatic ray-traced CIR updates in the selected environment **without** `--with-noise`. Expect `Added noise: fixed to zero`, followed by CIR updates with `sigma_max=0` and `ack=True`. CIR updates are normally no faster than one per 0.5 seconds; native CUDA CE processes the live IQ stream slot by slot using the latest CIR.

The GUI should show the scene/CIR and fresh E2 MCS, BLER, DRB rate, and UL PUSCH SNR. Statistics come exclusively from E2, with no Quectel signal telemetry or fabricated SINR. In Terminal 1, run `./scripts/rk verify` and read a fresh statistics sample; repeat the manual UL/DL tests if comparing throughput. Check new UHD late/underflow, RX overflow, and UL-failure events in the private gNB log.

Close the GUI or press Ctrl+C in Terminal 2, then restore the reference from Terminal 1:

```bash
./scripts/rk cir-unit
./scripts/rk verify
```

Closing the GUI leaves its last CIR/noise parameters active until this explicit restoration.

## 6. Run realtime ray-traced CIR with added noise

In Terminal 2 with the same selected environment:

```bash
./scripts/rk gui
```

This is shorthand for `config/b01-rm500q/gui --with-noise --send-cir`. Expect `Added noise: GUI parameters forwarded unchanged` and `ack=True`. With the default GUI controls, SNR offset is -50 dB, Max noise std is -4 dB, and relay output reports `sigma_max` approximately 0.398107. Those GUI parameters are distinct from the gNB's 25 dB PUSCH power-control target. The value 0.398107 is a noise parameter/cap, not an SNR measurement.

Repeat verification and, if desired, UL/DL tests under the same scene/UE position, traffic direction, and duration used for comparison. Record CIR ACKs, E2 statistics, iperf receiver throughput, and UHD events. An ACK establishes control-update acceptance, not an IQ deadline or long-term realtime guarantee. OAI scheduler-side PUSCH SNR need not vary monotonically with CIR path gain or GUI noise controls.

Close the GUI, restore unit CIR, and verify again:

```bash
./scripts/rk cir-unit
./scripts/rk verify
```

## 7. Optional automated realtime checks

Keep the gNB/UE running, close any manually launched GUI, and stop iperf clients first. Run these **one at a time** in a local desktop terminal with the selected environment:

```bash
# Real GUI, automatic ray-traced CIR, zero added noise, and 70 radio pings.
./scripts/rk python config/b01-rm500q/tools/verify_mps_gui.py

# Repeat with nonzero GUI noise parameters forwarded to the emulator.
./scripts/rk python config/b01-rm500q/tools/verify_mps_gui.py --with-noise
```

Each check opens its own GUI for about 45 seconds, verifies actual gNB/GUI membership in the same MPS server, sends 70 radio-bound pings, checks actual CIR requests/ACKs and forwarded noise parameters, and checks new UHD markers, RX overflow, and UL failures. It closes its GUI and restores unit CIR afterward. Results are written to ignored `config/b01-rm500q/results/mps-gui-validation*.json`, with `GUI_noise_enabled` identifying the mode.

Inspect the `passed` field and individual counters. Nonzero noise parameters establish that noise was forwarded; they do not calibrate physical SINR or received noise power. A short pass does not establish sustained-load or 30-minute stability. Historical long-load runs encountered UHD timing errors and a throughput drop that recovered after restart; keep that limitation in the experiment report.

## 8. Shut down and restart

Close the GUI and stop iperf clients/server with Ctrl+C, then:

```bash
./scripts/rk stop
./scripts/rk status
deactivate
unset RK_VENV
```

Stop removes this profile's GUI/relay, QMI session, UE RF, gNB, RIC/xApp, MPS, and nine core services while preserving credentials and database volumes. Unsetting `RK_VENV` returns future launchers to the retained original `.venv`. Native B01 remains outside this workspace and is referenced through `references/oai-b01`.


After shutdown, restart from section 3 using the same installed environment. Keep database volumes and credentials for later runs.
