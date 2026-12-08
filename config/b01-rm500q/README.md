# B01 aligned RK deployment configuration

This directory belongs to the standalone deployment workspace. See the [installation manual](../../docs/INSTALLATION_MANUAL.md) for source retrieval, host/Python dependencies, native builds, and core provisioning. Use the [operation manual](../../docs/OPERATION_MANUAL.md) after installation. The original machine reuses its frozen B01 reference and existing core; skip new-host initialization there.

This entry point runs a separately built **OAI v2.4.0 with ported RK interfaces and plugins**, using B01's stock UHD 4.6, ASN1C, SIMDe, and existing nine-service core. It launches neither the native B01 gNB nor the legacy B200 Compose/GUI scripts.

The radio acceptance baseline fixed on December 1, 2026 is **RK-RX45-SNR25-20261201**: actual RX gain 45 dB, PUSCH closed-loop target 25 dB, TX gain 69.75 dB, n78 at 3.600 GHz, 40 MHz, 106 PRBs, and 7DL+S+2UL. A new `--stats` start defaults to `gnb.rt.rx45.snr25.conf`; the gain and target can also be specified explicitly below. The original manifest and acceptance record are in `baselines/RK-RX45-SNR25-20261201/`. The December 8 workspace deployment manifest is in `baselines/RK-RX45-SNR25-20261208/`; it retains the radio settings and supplies the file hashes checked at startup and verification. Native B01 remains an independently frozen reference.

The normal workflow includes `gui --with-noise --send-cir`, which automatically sends GUI multipath and noise parameters. The gNB first applies a unit CIR with zero added noise for attachment, then uses the noisy dynamic CIR after the GUI begins sending. The measured UL receiver rate of 24.5 Mbit/s used a unit CIR, zero added noise, and no running GUI. Sustained throughput and long-term stability with the noisy GUI remain unverified.

Use `live-cir --stats` and `config/b01-rm500q/gui` for live GUI CIR and real E2 statistics. `--stats` defaults to the RK timing configuration and a private MPS instance shared by clients with the same UID; see [B01_realtime_MPS.md](../../docs/B01_realtime_MPS.md) and [B01_GUI_commands.md](../../docs/B01_GUI_commands.md). Check `run status` for the actual runtime state. Statistics come exclusively from FlexRIC MAC-SM and include MCS, BLER, DRB rate, PRB counts up to 106, and PUSCH SNR. The original E2 acceptance is documented in [B01_xapp_stats.md](../../docs/B01_xapp_stats.md). The original file-based `unit-cir` mode remains available and does not receive GUI updates.

Run from the deployment workspace root:

```bash
# Query and verify the current link.
config/b01-rm500q/run status
config/b01-rm500q/run verify

# Start the complete link from a stopped state; send 20 modem-bound pings.
config/b01-rm500q/run start --stats --stage live-cir --rx-gain-db 45 --pusch-snr-db 25 --count 20
# Separate desktop terminal: automatically send noisy GUI CIR updates.
config/b01-rm500q/gui --with-noise --send-cir

# Keep gNB/core running; perform 10 CFUN0-to-1 cycles with fresh
# authentication and three pings per cycle, leaving the link online.
config/b01-rm500q/run re-registration

# Stop this profile's QMI session/routes, modem, gNB, and nine core services.
config/b01-rm500q/run stop
```

Actions hold this profile's lifecycle lock and run serially. AT access exclusively uses primary interface if02; QMI uses direct stock `qmicli`. Do not run other AT/QMI tools concurrently. `minimal`, `ldpc`, and `unit-cir` are distinct stages. To switch stages, first run `disconnect`, `radio-off`, and `gnb-stop`, then `gnb-start --stage ...`, `register`, `connect`, `ping`, and `collect`. Do not run the native B01 gNB or another B210 capture process concurrently.

For the historical RX40/15 dB experiment, stop first, then use `run start --stats --stage live-cir --rx-gain-db 40 --pusch-snr-db 15 --count 20` to select `gnb.rt.rx40.conf`. The original 58/15 dB reference requires explicit `--rx-gain-db 58 --pusch-snr-db 15`; a new `--stats` start without gain/target arguments selects 45/25 dB. Management commands identify the actual running settings from the process record. Frozen B01 and the original `gnb.rt.conf` are retained. Local results are in `results/rx-gain-40db-experiment.json`: manual UL receiver throughput was about 0.693 Mbit/s and a short DL test reached about 84.5 Mbit/s. The earlier automated UL test hit an outer 35-second deadline; that deadline does not establish a radio disconnection.

For the PUSCH 20 dB reference, stop first, then use `run start --stats --stage live-cir --rx-gain-db 40 --pusch-snr-db 20 --count 20` to select `gnb.rt.rx40.snr20.conf`. Relative to RX40/15, only `pusch_TargetSNRx10` changes from 150 to 200. Manual UL receiver throughput was about 1.32 Mbit/s; concurrent E2 PUSCH SNR averaged about 20.3 dB, first-transmission BLER about 20.4%, and MCS ranged from 0 to 2. See local `results/pusch-snr20-experiment.json`.

For RX40/PUSCH25, stop first, then use `run start --stats --stage live-cir --rx-gain-db 40 --pusch-snr-db 25 --count 20` to select `gnb.rt.rx40.snr25.conf`. Relative to the 20 dB reference, only `pusch_TargetSNRx10` changes from 200 to 250. Manual UL receiver throughput was about 3.44 Mbit/s; E2 SNR averaged about 23.6 dB, first-transmission BLER about 9.5%, and MCS was mainly 2 with a maximum of 4. See local `results/pusch-snr25-experiment.json`.

The fixed RX45/PUSCH25 operating point uses `gnb.rt.rx45.snr25.conf`: `att_rx=25`, actual UHD RX gain 45 dB, PUSCH target 25 dB, P0 -90 dBm, PUCCH target 20 dB, and TX gain 69.75 dB. The unit-CIR reference passed 20/20 pings and a manual UL receiver test at 24.5 Mbit/s. Concurrent MCS averaged 16.6 and reached 19; first-transmission BLER averaged about 9.4%, and E2 SNR about 33.3 dB. Loaded SNR exceeded the 25 dB target, so power-control tracking still needs investigation. A 30-second test does not establish long-term stability. See local `results/rx45-snr25-experiment.json`, the frozen acceptance record, and the workspace [operation manual](../../docs/OPERATION_MANUAL.md).

When online, `verify` checks frozen files, software/library hashes, actual RF readbacks, loaded plugins and process maps, fresh modem registration, return routing, and three radio-bound pings. Offline, it checks files and explicitly reports that live attachment was not tested. `status` does not change RF or sessions. `collect` exports redacted stage logs, generated MIB/SIB1 XER, actual library maps, real-time scheduling, and UPF/ext-DN routes.

## Files and credentials

- `gnb.conf` is byte-identical to frozen B01: 3.600 GHz, n78, 40 MHz, 106 PRBs, and actual TX gain 69.75 dB. Startup includes `-E --continuous-tx`.
- `software.lock.json` pins source versions, adaptation patches, build artifacts, and libraries; `images.lock.json` pins the reused core images.
- `core-config.template.yaml` is a public reference with placeholder passwords. `compose.core-reuse.yaml` is a minimal overlay for the original B01 Compose definition. The lifecycle verifies image IDs before using `docker start` on existing containers; it does not reinitialize the database.
- `secrets/` has mode 0700, its files have mode 0600, and Git ignores them. On the original host, actual SIM credentials were copied read-only from B01. This directory holds the profile's separate QMI state. Do not copy real credentials into templates, documents, or terminal output.
- Raw logs remain in private `logs/`; complete redacted local evidence is in `results/`. Redacted acceptance evidence prepared for review is in `validation/`, which this public workspace also excludes from Git.

## Rebuild

Preparation scripts never overwrite or reset an existing `build/source`. Official RK and FlexRIC are fetched into `references/` using `references.lock.json`; the original host reuses frozen B01 read-only through `references/oai-b01`. Deployment changes live in this workspace's configurations, tools, patches, and small overlays.

```bash
# Check reconstruction and hashes without changing existing source trees.
python3 config/b01-rm500q/tools/prepare_source.py --check

# Reconstruct only when build/source does not exist.
python3 config/b01-rm500q/tools/prepare_source.py
bash config/b01-rm500q/build.sh
```

The separate E2 build uses the same OAI v2.4, UHD 4.6, and GPU dependencies. Preparation refuses to overwrite either existing source directory. `--check` validates reconstruction in a temporary directory:

```bash
python3 config/b01-rm500q/tools/prepare_e2.py --check
# Only when both build/source-e2 and build/flexric-source are absent:
python3 config/b01-rm500q/tools/prepare_e2.py
bash config/b01-rm500q/build-flexric.sh
bash config/b01-rm500q/build-e2.sh

# After the E2 build, and only when build/ran-rt is absent:
python3 config/b01-rm500q/tools/build_rt_loader.py
```

FlexRIC, SM libraries, and the Python SDK install under this profile's `build/`, without changing system installations. `e2-source.lock.json` records E2AP_V2/KPM_V2_03 and source pins; `e2-software.lock.json` records measured artifacts. After relinking, restore the new binary's file capabilities and explicitly review/update the locks. Startup does not automatically accept new hashes.

`build/ran-rt` reuses the locked native executable and original CUDA plugins, rebuilding only the corrected CPU CIR loader. `rt-software.lock.json` pins both patch and artifacts. A short real GUI dynamic-CIR test passed; see local `validation/rt-mps/`. High UL first-transmission BLER remains unresolved; attachment and ping success do not establish LDPC performance.

Builds reuse B01's ASN1C, SIMDe, and private build dependencies read-only, explicitly selecting both stock UHD 4.6 headers and libraries. RK's additional GPU dependency uses the installed CUDA 13.0 SDK through RUNPATH. The static CIR runtime API must report 13000, and the LDPC dynamic runtime in actual process maps must be 13.0. The native build scripts do not install or replace system libraries. Changes or rebuilds require reviewed software locks and renewed verification; startup does not automatically accept changed hashes.

Relinking removes executable file capabilities. Set `cap_sys_nice,cap_ipc_lock=ep` only on the new RK executable before startup. An administrator can run `setcap`, or use the validated temporary Docker helper with no network: mount only that executable, drop all capabilities, add only `SETFCAP,DAC_OVERRIDE`, and run `/sbin/setcap`. Do not grant capabilities to entire directories or unrelated system files.

## Recovery and rollback

After a normal stop, the historical file-based reference can be started with `start --stage unit-cir`. Following USB re-enumeration, the entry point rediscovers devices by serial number and USB parent rather than fixed ttyUSB/cdc-wdm/wwan indices. A correctly configured MBN is retained without repeated loading or cold starts. If the standard audit detects incorrect ROW, AutoSel, or effective SA78 settings, preserve evidence and follow the validated recovery procedure. A complete power cycle requires physical action; CFUN cycling is not equivalent.

For rollback, stop this profile, retain named database volumes and private credentials, then return to the desired version. The December 1 cleanup removed legacy B200/ocudu/experimental configurations, captures, duplicate environments, historical backups, failed builds, and intermediates, while retaining the B01-aligned RK source, patches, locked programs, environment, credentials, and evidence. The original six RK tracked changes and 39 OAI patch changes were preserved; the December 8 workspace refactor stores deployment changes as patches/overlays and retains the legacy checkout in a private archive outside the workspace. Native B01 at `/home/nyu/OAI_B210_RM500Q_Baseline` remains unchanged, with all 17 frozen files verified. See local `results/cleanup-20261201.json` and the current [operation manual](../../docs/OPERATION_MANUAL.md). Avoid global reset/prune, database-volume deletion, using B01 as an experiment directory, or concurrent core/gNB deployments.

An unresolved issue occurred during sustained GUI/CIR plus DL traffic: UHD late/underflow events, UE loss of synchronization, and RRC reestablishment were followed by throughput around 5-9 Mbit/s; restarting restored throughput. Short tests do not establish that sustained-load stability is fixed. See local `results/incident-20261201T220012.json`.

To return to the native B01 reference, first stop this RK gNB completely, then run B01's validated steps serially. That is a B01 reference test rather than RK acceptance. Complete physical cold starts, neural receiver/demapper paths, RF effects of ray-traced GUI multipath CIR, complex noise, 30-minute stability, and sustained throughput remain separate acceptance items.
