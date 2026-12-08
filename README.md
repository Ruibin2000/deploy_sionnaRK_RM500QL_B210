<!--
SPDX-FileCopyrightText: Copyright (c) 2024-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->
# deploy_sionnaRK_RM500QL_B210

[Operation manual](OPERATION_MANUAL.md) · [Deployment profile](config/b01-rm500q/README.md) · [Migration report](docs/B01_migration_report.md) · [Realtime and MPS changes](docs/B01_realtime_MPS.md) · [E2 statistics](docs/B01_xapp_stats.md) · [Source versions](references.lock.json) · [Official Sionna RK](https://github.com/NVlabs/sionna-rk)

This standalone workspace deploys the official **NVIDIA Sionna Research Kit** with a USRP B210 and a commercial Quectel RM500Q-GL UE on DGX Spark. Deployment changes live here as configurations, patches, tools, and documentation. Official RK, OAI, and FlexRIC are external references pinned by commit in `references.lock.json`; their source histories are not copied into this repository.

The deployment combines **OAI v2.4.0, stock UHD 4.6, and the RK CUDA channel emulator**. The Sionna RT GUI sends multipath CIR and noise parameters to the emulator, which applies them to the gNB's live IQ stream. CIR updates and IQ processing run at separate rates: ray tracing updates the channel at approximately 2 Hz, while the emulator processes the radio stream slot by slot.

Initial integration and short experiments have passed. The measured **24.5 Mbit/s UL receiver throughput** used a unit CIR with zero added noise. Long-duration stability and sustained throughput with the noisy GUI have not been validated; a previous sustained-load run encountered UHD timing errors and a throughput drop that recovered after restart.

## Changes from official Sionna RK

CUDA LDPC, CUDA channel emulation, CIR control, and E2 integration originate in RK. This deployment adapts and tunes those components for the validated B210 and commercial UE setup:

- Port the RK OAI changes to the Native B01 OAI v2.4.0 base, retaining stock UHD 4.6 and the existing nine-service core and subscriber database.
- Use native gNB and Quectel lifecycle tools with software hashes, RF readback checks, separate credentials, and scoped startup and shutdown.
- Configure n78 at 3.600 GHz, 40 MHz, 106 PRBs, and 7DL + special + 2UL, with the radio gains and power-control targets below.
- Apply reviewed timing and CPU placement, including `sl_ahead=8` and `min_rxtxtime=8`, and run gNB and GUI clients under the same private CUDA MPS instance.
- Fix CIR loader parsing and locking, and give RX and TX independent snapshots of channel updates.
- Adapt the GUI for automatic CIR transmission with optional noise and compact statistics sourced exclusively from E2 MAC-SM. Quectel telemetry is not a GUI statistics source.

## Current radio settings

| Setting | Value |
| --- | --- |
| gNB | OAI v2.4.0 with ported RK plugins and E2 |
| RF device and UE | USRP B210 / Quectel RM500Q-GL |
| Band and center frequency | n78 / 3.600 GHz |
| Bandwidth and subcarrier spacing | 40 MHz / 106 PRBs / 30 kHz |
| Sample rate | 46.08 MS/s |
| TDD pattern | 5 ms: 7DL + S + 2UL; S has 6DL, 4 guard, 4UL symbols |
| Actual RX / TX gain | 45 dB / 69.75 dB |
| PUSCH / PUCCH target SNR | 25 dB / 20 dB |
| PUSCH nominal P0 | -90 dBm |

The frozen radio acceptance record is `RK-RX45-SNR25-20261201`. The directory relocation has a separate deployment manifest, `RK-RX45-SNR25-20261208`; it preserves the radio settings and the original frozen record.

## Deploy on another Spark

Use a native ARM64 Spark with DGX OS / Ubuntu 24.04, the NVIDIA GPU driver and CUDA MPS, and Docker access. The setup command obtains pinned public sources, installs Python dependencies, and builds OAI, RK plugins, and FlexRIC locally. `--install-system-deps` installs the Ubuntu build dependencies and CUDA 13.0 toolkit if missing.

```bash
git clone https://github.com/Ruibin2000/deploy_sionnaRK_RM500QL_B210.git
cd deploy_sionnaRK_RM500QL_B210
./scripts/rk setup --init-local
```

Fill the ignored `config/b01-rm500q/secrets/sim_credentials.env` and `rf_safety.json` with the actual SIM and RF setup. Then:

```bash
./scripts/rk setup --install-system-deps --usrp-serial YOUR_B210_SERIAL
./scripts/rk provision
./scripts/rk start
# Separate desktop terminal, from the same checkout:
./scripts/rk gui
```

Use `./scripts/rk setup --plan` to inspect the deployment stages, or `./scripts/rk setup --check` to check host prerequisites without installing or starting services. New-host setup and core provisioning do not start RF. SIM credentials, raw logs, virtual environments, downloaded reference sources, and build artifacts are excluded from Git.

The deployment recipes are provided for reproduction. A clean-machine rebuild and RF acceptance on a second Spark have not yet been completed; cloning alone does not install dependencies or transfer private SIM credentials.

## Run the current installation

The current checkout remains `/home/nyu/Sionna_RK_workspace`. Its private environment, build artifacts, credentials, and existing nine-service core have been preserved. It reuses the independently frozen Native B01 through `references/oai-b01`; skip new-host provisioning on this machine.

From the workspace root, run `./scripts/rk start`, then `./scripts/rk gui` in a separate desktop terminal. `gui` starts automatic CIR updates with noise enabled. Use `./scripts/rk status` to inspect the experiment and `./scripts/rk stop` to shut it down. The [operation manual](OPERATION_MANUAL.md) includes manual UL and DL iperf tests and unit-CIR restoration.

To repeat the experiments in a clean Python environment on this machine, follow the manual's separate-venv workflow. Set `RK_VENV` in every terminal to select that environment; the default remains `.venv`. `scripts/rk check-env --sdk --gpu` checks the Python lock, native SDK import, and small GPU operations before radio validation. The manual tests unit CIR, realtime ray-traced CIR without added noise, and realtime CIR with noise as separate stages.

## Repository layout

| Path | Purpose |
| --- | --- |
| `scripts/` | Setup, private core provisioning, and the `scripts/rk` entry point |
| `config/b01-rm500q/` | Local deployment, OAI adaptations, software locks, tools, and acceptance records |
| `config/b01-reference/` | Public B01-compatible dependency recipes and core templates for a new host |
| `docs/` | Deployment documents and the original upstream README |
| `references.lock.json` | Official source URLs and exact revisions |
| `references/` | Ignored local reference checkouts; created by setup |
| `OPERATION_MANUAL.md` | Current startup, GUI, traffic tests, verification, and shutdown instructions |

The original Native B01 and private repository backups remain outside this workspace. A new host prepares a B01-compatible source/dependency reference locally, without needing this user's home directory or the private fork.

## Upstream and license

Upstream: [NVlabs/sionna-rk](https://github.com/NVlabs/sionna-rk). The [original upstream README](docs/upstream-README.md) includes the platform introduction and citation. Official documentation is available at [NVIDIA Sionna RK](https://nvlabs.github.io/sionna/rk).

The RK Apache 2.0 license is retained in [LICENSE](LICENSE). External sources and their licenses remain with their upstream projects; copied core reference templates include the upstream license in `config/b01-reference/`.
