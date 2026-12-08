<!--
SPDX-FileCopyrightText: Copyright (c) 2024-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->
# deploy_sionnaRK_RM500QL_B210

[Installation manual](docs/INSTALLATION_MANUAL.md) · [Operation manual](docs/OPERATION_MANUAL.md) · [Deployment profile](config/b01-rm500q/README.md) · [Source versions](references.lock.json)

A deployment workspace for **NVIDIA Sionna Research Kit, OAI v2.4.0, USRP B210, and Quectel RM500Q-GL** on DGX Spark. Deployment configuration, patches, tools, and documentation live here; official RK, OAI, and FlexRIC remain external references pinned by commit.

The Sionna RT GUI supplies multipath CIR and optional noise parameters to the native RK CUDA channel emulator, which processes the gNB's live IQ stream. GUI statistics come exclusively from E2 MAC-SM.

## Documentation

| Document | Use it for |
| --- | --- |
| [Installation manual](docs/INSTALLATION_MANUAL.md) | A fresh Spark: host dependencies, Python environment, OAI/RK/FlexRIC builds, B210 and Quectel preparation, and core provisioning |
| [Operation manual](docs/OPERATION_MANUAL.md) | An installed system: select the environment, start/verify the link, run CIR/noise and traffic tests, and shut down |
| [Deployment profile](config/b01-rm500q/README.md) | Configuration, software locks, rebuild details, and historical operating points |
| [Migration report](docs/B01_migration_report.md) | Original B01-to-RK migration evidence |
| [Realtime and MPS](docs/B01_realtime_MPS.md) | Timing, CPU placement, MPS sharing, and CIR-loader changes |
| [E2 statistics](docs/B01_xapp_stats.md) | Measurement sources, definitions, and GUI statistics behavior |

## Changes from official RK

RK supplies CUDA LDPC, channel emulation, CIR control, and E2 integration. This workspace adapts those components to the B210/commercial-UE deployment:

- Port RK interfaces/plugins to the B01 OAI v2.4.0 base with stock UHD 4.6.
- Add native gNB/Quectel lifecycle tools, software locks, and a fixed radio profile.
- Apply reviewed timing, CPU placement, and private CUDA MPS sharing.
- Fix CIR parsing, locking, and independent RX/TX snapshots.
- Add automatic GUI CIR updates, optional noise forwarding, and E2-only statistics.

## Workspace contents

`config/b01-rm500q/` contains the deployment and patches. `config/b01-reference/` contains public dependency/core recipes. `scripts/` provides setup and runtime tools. `references.lock.json` pins external sources; their local checkouts, credentials, environments, build outputs, and raw logs are excluded from Git.

## Upstream and license

[Official Sionna RK](https://github.com/NVlabs/sionna-rk) · [Official documentation](https://nvlabs.github.io/sionna/rk) · [Original upstream README](docs/upstream-README.md)

The RK Apache 2.0 license is retained in [LICENSE](LICENSE). External sources retain their upstream licenses; copied core templates and OAI overlays include the corresponding license files.
