# Real E2 statistics in the B01 GUI

December 1, 2026, America/New_York. This document records initial E2 statistics acceptance and the shutdown state at that time. Use `run status` for the current state. The E2 build remains separate from the earlier build that passed ten re-registrations. Later RK timing, MPS, and real GUI dynamic-CIR validation is in [B01_realtime_MPS.md](B01_realtime_MPS.md).

## Start

From `/home/nyu/Sionna_RK_workspace` on the original host, or your checkout root elsewhere:

```bash
config/b01-rm500q/run start --stats --stage live-cir --count 20
# Another local desktop terminal:
config/b01-rm500q/gui
```

`--stats` manages this profile's RIC, E2-enabled gNB, and read-only statistics xApp. See [B01_GUI_commands.md](B01_GUI_commands.md) for staged startup, CIR sending/restoration, and shutdown. The original build without `--stats` can still be selected after stopping with `run start --stage unit-cir --count 20`. Management chooses the build from the recorded binary. `run stop` targets only this profile's services and preserves database volumes.

## Data sources and measurement definitions

The data path is `gNB E2 MAC indication -> native FlexRIC RIC -> Python xApp -> ZMQ localhost:5558 / ue_stats -> installed GUI subscriber`. MAC-SM ID142 is subscribed at 10 ms, with sampling/publication approximately every 100 ms. Statistics use no Quectel AT/QMI signal telemetry, fabricated data, or other gNB subscription. The xApp checks PLMN00101 and gNB ID3584.

| GUI metric | Actual E2 source and units |
| --- | --- |
| UL/DL MCS | OAI MAC `ul_bler_stats.mcs` / `dl_bler_stats.mcs`, range 0-28 |
| UL/DL BLER | BLER from the same MAC statistics, ratio0-1 |
| UL/DL DRB rate | Difference in accumulated RLC-PDU bytes for MAC LCID4-63 divided by native measurement time difference, Mbit/s |
| UL/DL PRBs | MAC `current_rbs` snapshot, range 0-106; not interval-average utilization; later removed from the default GUI plots |
| gNB UL PUSCH SNR | E2 `pusch_snr`, OAI `sched_ctrl.pusch_snrx10/10`, dB; UL curve only |

DRB rate excludes SRB, MAC padding, and HARQ retransmissions. It may include RLC headers and RLC retransmissions, so it is not IP/application goodput. Protocol-compatible JSON keys remain `goodput_up/down`; the GUI labels the metric DRB rate and expands the vertical axis using measurements. The first sample and counter resets produce no rate. Missing UEs or more than one second without a fresh E2 measurement clears data; more than 1.5 seconds without any GUI statistics packet clears history, avoiding stale values being presented as live.

MAC BLER is a filtered ratio of failed first transmissions entering the first HARQ retransmission, updated every ten frames: `0.9*old + 0.1*(delta round1/delta round0)`. With no new TBs it may retain the previous value. It is not final packet loss after HARQ exhaustion. Later GUI changes separate actual RNTIs rather than merging re-registration contexts into one `UE 0` curve. CUDA LDPC already showed elevated UL first-transmission retransmissions in earlier tests without GUI/CIR; the problem cannot be attributed entirely to GUI, and the MPS fix did not claim to solve it.

The original package hid the entire statistics panel when history was empty. The fix retains panels/empty axes and shows waiting/stale state during interruptions, then resumes real curves on fresh data. An initial compact layout reduced plots from 510x230 to 400x130 logical pixels and adapted to window height; later layouts are described in the GUI command document. `UL SNR (dB)` is the compact PUSCH SNR label. Empty panels were actually rendered offline with software EGL, without restarting RF.

MAC-SM provides PUSCH/PUCCH SNR but no direct SINR field. SINR was therefore omitted as requested, without changing radio configuration to request measurements or sourcing missing values from Quectel. OAI PUSCH SNR includes scheduler-side normalization and must not be relabeled receiver SINR. SNR is MAC's most recent value; each E2 message does not necessarily represent a new PHY measurement. PUCCH SNR remains in published E2 messages; the default plot uses PUSCH SNR.

## Build and minimal adapters

The OAI base remains B01 v2.4.0 `91e7030cf8adefce502f0701fb7aaa1d512379df`, using a separate source tree with adapted RK plugins. Stock UHD4.6, ASN1C/SIMDe, and CUDA13.0 retain the migration settings. New `build/source-e2` and `build/ran-e2` did not overwrite `build/source` or `build/ran`. `gnb.e2.conf` equals the full frozen B01 radio configuration plus one loopback E2 section; frequency,40 MHz/106 PRBs, FFT1536,46.08 MS/s, TX/RX gains, clocks, and core were unchanged at this acceptance stage.

FlexRIC was pinned to the RK reference's commit `1f571c18b81deeb627ffce1102fea3f9da3f62a7`, with E2AP_V2/KPM_V2_03. Its private profile installation uses neither global SM libraries nor the legacy container SDK. RAN adaptations cover the version-specific `fr_args_t.ip` interface, a scheduler lock for MAC observation, and replacement of the old LCID3 byte count with actual DRB LCID4-63 totals. Scheduling policy, PRACH, and UHD driver were unchanged.

SDK adaptations add explicit private configuration/SM paths and missing SWIG types for nested gNB IDs. Source/software locks, two adapter patches, and preparation/build entry points are under `config/b01-rm500q/`. Historical upstream FlexRIC test fixtures were incompatible with this environment; the build explicitly set `UNIT_TEST=FALSE`, and full upstream test-suite success was not claimed.

Shutdown first asks the xApp to exit, then stops gNB/RIC. SDK cleanup was observed to wait indefinitely, so shutdown uses bounded INT/TERM/KILL only for processes whose PID, start time, and command line match the owned records, then confirms disappearance. Other RIC/xApp processes are not terminated.

After radio failure, stale QMI handle/CID values may return NoEffect or time out. Disconnect now queries packet-service state using a new client first. If clearly disconnected, it cleans only this profile's recorded address/peer route. If stop fails and service remains active/unknown, it retains the record. Following the requested shutdown, CFUN0, stopped gNB/RIC/xApp and nine core services, QMI residue cleanup, and port cleanup were confirmed; database volumes remained.

## Measurements and limits

With a physical B210/RM500Q, unit initial CIR, and CUDA LDPC/CIR, E2Setup, MAC subscription, UE registration/PDU, and 20/20 wwan0-bound radio pings passed. Mean RTT was 25.905 ms. Actual maps contained the profile's E2 SM libraries, CUDA plugins, stock `libuhd.so.4.6.0`, and CUDA13.0 runtime.

The installed GUI subscriber/history functions received216 real samples during short eight-second TCP tests in both directions:

| Direction | Samples during traffic | Application receiver rate | Peak instantaneous DRB rate |
| --- | ---: | ---: | ---: |
| UL | 120 | 1.381 Mbit/s | 1.543 Mbit/s |
| DL | 86 | 49.800 Mbit/s | 109.041 Mbit/s |

Both directions reached PRB106 and showed actual MCS changes. These were short functional tests rather than stable-throughput acceptance. DL TCP recorded 393 retransmissions, so performance acceptance was not claimed. Core retained B01's20 Mbps session AMBR, while measured DL application throughput exceeded that value; AMBR rate enforcement was therefore not established. Core/radio settings were not changed merely to obtain statistics.

Replay of 216 real samples checked adaptive rate axes, the PRB106 range, timeout cleanup, and stale-message cleanup. Separate real E2 messages checked SNR. No GUI window was opened automatically in this initial test; it covered the real subscriber/history processing, not window rendering or RF effects of ray-traced multipath CIR.

Detailed evidence remains in ignored local `config/b01-rm500q/validation/e2-stats/`; the public summary is in [acceptance.json](../config/b01-rm500q/baselines/RK-RX45-SNR25-20261201/acceptance.json). Raw logs, SQLite databases, and measurement journals remain in ignored `logs/` / `results/`. Actual SIM credentials were not committed.
