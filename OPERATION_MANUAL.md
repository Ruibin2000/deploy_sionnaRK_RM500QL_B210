# B210 and Quectel operation manual

[Overview](README.md) · [Deployment profile](config/b01-rm500q/README.md) · [Realtime and MPS](docs/B01_realtime_MPS.md) · [E2 statistics](docs/B01_xapp_stats.md)

This manual first recreates the Python environment on the **current Spark**, using the existing locked native OAI/RK build, B210, Quectel RM500Q-GL, private SIM configuration, and nine-service core. It then validates unit CIR, ray-traced multipath CIR, and added noise separately. The original `.venv` is retained. Creating a Python environment does not rebuild the native gNB, CUDA plugins, or FlexRIC SDK.

On the original machine, the checkout is `/home/nyu/Sionna_RK_workspace`. Use your checkout root elsewhere. Commands are intended for separate terminals where indicated; complete each stage before proceeding.

## 1. Check the current deployment and stop an active experiment

```bash
cd /home/nyu/Sionna_RK_workspace
./scripts/rk status
```

If an experiment is running, close its GUI, stop any iperf client/server, and run `./scripts/rk stop` before switching environments. Keep the existing core containers, database volumes, credentials, native build artifacts, and `references/oai-b01`. Current-host environment validation does not require `setup --install-system-deps` or `provision`.

Fixed radio settings:

| Setting | Value |
| --- | --- |
| Carrier | n78 / 3.600 GHz / 40 MHz / 106 PRBs |
| SCS / sample rate | 30 kHz / 46.08 MS/s |
| TDD | 7DL + special + 2UL |
| Actual RX / TX gain | 45 dB / 69.75 dB |
| PUSCH / PUCCH target SNR | 25 dB / 20 dB |

## 2. Create and install a separate Python environment

Use Python 3.12, matching the retained native FlexRIC Python SDK. Choose a new environment directory; if it already exists, select another name to obtain a clean environment.

```bash
cd /home/nyu/Sionna_RK_workspace
umask 077
export RK_VENV="$PWD/.venvs/rk-validation"
python3.12 -m venv "$RK_VENV"
source "$RK_VENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r requirements.lock.txt
python -m pip check
```

`requirements.lock.txt` pins the Python packages and the Sionna RT GUI Git commit. Keep installation failures visible and resolve them before starting the radio. Do not silently replace pinned versions to get past an error.

`RK_VENV` selects the interpreter used by the GUI, CIR relay/control, E2 xApp, and statistics checks. Activating a shell environment alone does not configure all launchers. Without `RK_VENV`, they use the original workspace `.venv`. Native gNB/CUDA libraries remain governed by the software locks. AT/QMI lifecycle management retains the stock system Python and tools used by B01.

**Run this prefix in every new desktop terminal used for the experiment:**

```bash
cd /home/nyu/Sionna_RK_workspace
export RK_VENV="$PWD/.venvs/rk-validation"
source "$RK_VENV/bin/activate"
```

The environment directory and all private configuration/logs are Git-ignored.

## 3. Verify dependencies SDK and GPU before RF

From Terminal 1 with the new environment selected:

```bash
set -o pipefail
export RUN_DIR="$PWD/config/b01-rm500q/results/venv-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$RUN_DIR"
./scripts/rk python -c 'import sys; print(sys.executable); print(sys.prefix)'
./scripts/rk check-env --sdk | tee "$RUN_DIR/environment-check.txt"
./scripts/rk check-env --sdk --gpu | tee "$RUN_DIR/gpu-check.txt"
./scripts/rk setup --check
./scripts/rk verify
```

Expect the selected path under `.venvs/rk-validation`, matching locked dependency versions and GUI commit, successful GUI configuration/subscriber imports, and a successful native FlexRIC SDK import. `--gpu` additionally performs small PyTorch and Mitsuba/Dr.Jit CUDA operations; it opens no GUI window and starts no RF. Run these GPU checks while the experiment is stopped.

`setup --check` checks installed host prerequisites without installing packages. With the gNB stopped, `verify` should report that files passed and live acceptance was not checked.

Run the offline regressions in the same environment:

```bash
./scripts/rk python -m unittest discover -s tests -v
PYTHONPATH=config/b01-rm500q/tools ./scripts/rk python -m unittest discover -s config/b01-rm500q/tools -p 'test_*.py'
./scripts/rk python config/b01-rm500q/tools/test_native_cir_snapshot.py
```

The native snapshot test requires all gNBs stopped and port 5555 free. It tests the CPU CIR loader over local ZMQ, including concurrent snapshots and invalid-update rejection, without starting SDR/RF. Dependency/GPU checks alone do not establish radio or realtime acceptance.

## 4. Validate Quectel attachment and RK with unit CIR

Keep the GUI closed. In Terminal 1:

```bash
./scripts/rk start --rx-gain-db 45 --pusch-snr-db 25 --count 20
./scripts/rk status
./scripts/rk verify
./scripts/rk python config/b01-rm500q/tools/mps_runtime.py status
./scripts/rk python config/b01-rm500q/tools/cir_control.py config
```

The short `start` command selects `--stats --stage live-cir`. It starts/verifies the private MPS, core, gNB, RIC/xApp, Quectel registration, and QMI data session, then sends20 modem-bound pings. Before attaching the UE, startup applies **unit CIR with zero added noise**. Keep that reference active for the initial traffic tests.

Check registration/PDU success,20/20 bound pings, actual RX45/TX69.75, the tuned configuration, native CUDA LDPC/channel-emulator libraries, and gNB MPS membership. The native CIR configuration should report FFT1536, SCS30000, frequency3600000000,14 symbols, and 48 taps. A connected QMI address alone does not prove radio throughput or realtime performance.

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

## 5. Run manual UL and DL iperf reference tests

In Terminal 3, start the server, or reuse one already listening on5203:

```bash
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203
```

In Terminal 4, use the terminal prefix from section2, then read the current UE address and verify routing:

```bash
UE_IP=$(python -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
ip route get 192.168.79.135 from "$UE_IP"
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1 --forceflush
```

The route must use the Quectel modem interface. After UL finishes, run DL:

```bash
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -R -t 30 -i 1 --forceflush
```

Read `UE_IP` again after every reconnection. Record receiver throughput and compare with E2 statistics during traffic:

```bash
./scripts/rk python config/b01-rm500q/tools/stats_snapshot.py
```

The historical unit-CIR, zero-added-noise UL receiver result was 24.5 Mbit/s over 30 seconds. It is a reference measurement rather than a guaranteed minimum for each run. DRB rate differs from application throughput; MAC BLER is a filtered first-transmission HARQ statistic. Zero TCP retransmissions does not imply zero HARQ retransmissions.

## 6. Validate realtime ray-traced CIR with zero added noise

In Terminal 2, use the terminal prefix from section2, then:

```bash
config/b01-rm500q/gui --send-cir
```

This runs the GUI and automatic ray-traced CIR updates in the selected environment **without** `--with-noise`. Expect `Added noise: fixed to zero`, followed by CIR updates with `sigma_max=0` and `ack=True`. CIR updates are normally no faster than one per0.5 seconds; native CUDA CE processes the live IQ stream slot by slot using the latest CIR.

The GUI should show the scene/CIR and fresh E2 MCS, BLER, DRB rate, and UL PUSCH SNR. Statistics come exclusively from E2, with no Quectel signal telemetry or fabricated SINR. In Terminal 1, run `./scripts/rk verify` and read a fresh statistics sample; repeat the manual UL/DL tests if comparing throughput. Check new UHD late/underflow, RX overflow, and UL-failure events in the private gNB log.

Close the GUI or press Ctrl+C in Terminal 2, then restore the reference from Terminal 1:

```bash
./scripts/rk cir-unit
./scripts/rk verify
```

Closing the GUI leaves its last CIR/noise parameters active until this explicit restoration.

## 7. Validate realtime ray-traced CIR with added noise

In Terminal 2 with the same selected environment:

```bash
./scripts/rk gui
```

This is shorthand for `config/b01-rm500q/gui --with-noise --send-cir`. Expect `Added noise: GUI parameters forwarded unchanged` and `ack=True`. With the default GUI controls, SNR offset is-50 dB, Max noise std is-4 dB, and relay output reports `sigma_max` approximately0.398107. Those GUI parameters are distinct from the gNB's25 dB PUSCH power-control target. The value0.398107 is a noise parameter/cap, not an SNR measurement.

Repeat verification and, if desired, UL/DL tests under the same scene/UE position, traffic direction, and duration used for comparison. Record CIR ACKs, E2 statistics, iperf receiver throughput, and UHD events. An ACK establishes control-update acceptance, not an IQ deadline or long-term realtime guarantee. OAI scheduler-side PUSCH SNR need not vary monotonically with CIR path gain or GUI noise controls.

Close the GUI, restore unit CIR, and verify again:

```bash
./scripts/rk cir-unit
./scripts/rk verify
```

## 8. Optional automated short realtime checks

Keep the gNB/UE running, close any manually launched GUI, and stop iperf clients first. Run these **one at a time** in a local desktop terminal with the selected environment:

```bash
# Real GUI, automatic ray-traced CIR, zero added noise, and70 radio pings.
./scripts/rk python config/b01-rm500q/tools/verify_mps_gui.py

# Repeat with nonzero GUI noise parameters forwarded to the emulator.
./scripts/rk python config/b01-rm500q/tools/verify_mps_gui.py --with-noise
```

Each check opens its own GUI for about 45 seconds, verifies actual gNB/GUI membership in the same MPS server, sends70 radio-bound pings, checks actual CIR requests/ACKs and forwarded noise parameters, and checks new UHD markers, RX overflow, and UL failures. It closes its GUI and restores unit CIR afterward. Results are written to ignored `config/b01-rm500q/results/mps-gui-validation*.json`, with `GUI_noise_enabled` identifying the mode.

Inspect the `passed` field and individual counters. Nonzero noise parameters establish that noise was forwarded; they do not calibrate physical SINR or received noise power. A short pass does not establish sustained-load or30-minute stability. Historical long-load runs encountered UHD timing errors and a throughput drop that recovered after restart; keep that limitation in the experiment report.

## 9. Complete shutdown and return to the original environment

Close the GUI and stop iperf clients/server with Ctrl+C, then:

```bash
./scripts/rk stop
./scripts/rk status
deactivate
unset RK_VENV
```

Stop removes this profile's GUI/relay, QMI session, UE RF, gNB, RIC/xApp, MPS, and nine core services while preserving credentials and database volumes. Unsetting `RK_VENV` returns future launchers to the retained original `.venv`. Native B01 remains outside this workspace and is referenced through `references/oai-b01`.

## First deployment on another Spark

The sections above reuse this machine's existing native installation. For a separate supported Spark:

```bash
git clone https://github.com/Ruibin2000/deploy_sionnaRK_RM500QL_B210.git
cd deploy_sionnaRK_RM500QL_B210
./scripts/rk setup --plan
./scripts/rk setup --init-local
```

Fill the ignored SIM and RF files under `config/b01-rm500q/secrets/`, retaining mode 0600. Set the actual B210 serial and RF arrangement. Then:

```bash
./scripts/rk setup --install-system-deps --usrp-serial YOUR_B210_SERIAL
./scripts/rk provision
./scripts/rk start
```

Setup obtains pinned public sources, prepares dependencies, builds native artifacts, and records host-specific hashes without starting RF. Provisioning initializes that new host's core using its local SIM credentials. The original frozen-B01 host does not need provisioning. A complete clean build and RF acceptance on a second Spark remain unverified; cloning alone does not install host dependencies or transfer private credentials.
