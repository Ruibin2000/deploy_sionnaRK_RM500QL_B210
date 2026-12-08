# B01 and RK realtime tuning and GUI MPS

December 1, 2026, America/New_York. RK runtime strategies were integrated into a separate profile. Frozen B01, the original E2 configuration, and accepted binaries/libraries were retained. Use `run status` for the actual runtime state.

## Start and stop

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/run start --stats --stage live-cir --count 20
```

Start the GUI in a desktop terminal under the same user:

```bash
cd /home/nyu/Sionna_RK_workspace
config/b01-rm500q/gui
```

`--stats` defaults to `gnb.rt.rx45.snr25.conf`, with actual RX45 dB and PUSCH target25 dB. It starts/verifies this profile's MPS before starting the gNB and E2 xApp. The GUI launcher verifies the actual gNB PID's MPS membership, then checks its own membership after initialization. Original `gnb.rt.conf`, RX58/target15 dB, remains a reference. The normal GUI command adds `--with-noise --send-cir`. The frozen radio manifest and unit-CIR acceptance are in `config/b01-rm500q/baselines/RK-RX45-SNR25-20261201/`. Do not use the legacy root/Docker MPS launchers for this native workflow.

```bash
config/b01-rm500q/run verify
python3 config/b01-rm500q/tools/mps_runtime.py status
config/b01-rm500q/run stop
```

Stop closes the profile's recorded GUI/relay, then gNB, RIC/xApp, and private MPS, followed by the reused core. Database volumes remain. MPS refuses a direct quit while clients are present. Management commands select the actual configuration from process records.

## Integrated runtime strategies

| Item | Setting |
| --- | --- |
| TX preparation | `sl_ahead=8`, equivalent to 4 ms at 30 kHz SCS |
| UE response timing | `min_rxtxtime=8` |
| L1 RX/TX | CPU5 / CPU6, retaining OAI realtime priority |
| RU/USRP synchronous TX path | CPU7 |
| RU OFDM workers | CPUs8 and 9 |
| PHY pool | CPUs15-19, five workers |
| gNB default/auxiliary threads | CPUs13/14; explicit L1/RU/worker affinities override the default mask |
| Private MPS controller/server threads | CPUs0-4, separate from RAN realtime cores and GUI |
| GUI and computation threads | CPUs10-12, normal scheduling |
| GPU sharing | Same-UID private MPS; gNB cap80%, GUI cap20%; GUI client priority Below Normal |
| GUI load | Rasterized display,20 FPS, OptiX denoising off; GPU ray tracing for CIR,100000 samples/source, at most one update per0.5 seconds |

MPS percentages are client resource caps and priority is a driver scheduling hint, not a hard realtime resource reservation. See NVIDIA's [environment-variable documentation](https://docs.nvidia.com/deploy/mps/latest/appendix-environment-variables.html).

Startup checks local CPU topology: RAN CPUs must be higher-capacity cores and GUI CPUs separate. CPU governor, IRQ affinity, kernel, and global scheduler settings were unchanged. The private pipe is `/tmp/rk-b01-mps-1000`, mode 0700; profile-private logs are in `logs/mps/`. Cleanup targets only stale endpoints belonging to recorded profile processes whose PID/start-time/UID identities have exited.

Legacy `--reorder-thread-disable` is not part of this OAI v2.4 interface and was not copied. The optional old TX-writer patch and 24PRB timing driver are not loaded. The current synchronous TX path uses frozen USRP source on RU CPU7.

## Retained B01 conditions

OAI v2.4.0, stock UHD4.6, and the original nine-service core remain. The setup retains 3.600 GHz, n78,40 MHz,106 PRBs, FFT1536,46.08 MS/s, `-E --continuous-tx`, TX69.75, internal clock/time, and original physical connections. Initial timing acceptance used RX58/target15 dB; the later fixed operating point uses RX45/target25 dB. Historical references remain. Legacy24PRB frequency, PRACH, power, and DNN settings were not copied.

`gnb.rt.conf` is generated from `gnb.e2.conf` using six explicit timing/affinity additions and checked against the whitelist in `tools/realtime_profile.py`. `gnb.conf` remains byte-identical to frozen B01; E2 software locks protect `gnb.e2.conf`. The native executable and CUDA plugins remain locked artifacts. `build/ran-rt` replaces only CPU-side `libcir_zmq.so`; other libraries match the original E2 build byte for byte, as recorded by `rt-software.lock.json`. Explicit plugin/CIR-loader paths and runtime map checks prevent the symlinked executable from silently loading the old directory. The later workspace relocation changed runtime search paths and is recorded separately.

The independent rebuild entry point is `python3 config/b01-rm500q/tools/build_rt_loader.py`; it refuses an existing output directory. It applies `patches/cir-zmq-realtime.patch` to the original E2 CIR loader and rebuilds one CPU library with cached compiler arguments. The fix parses and fully validates JSON in linear time outside the lock, publishes the whole CIR in a short critical section with a priority-inheritance mutex, and retains separate RX/TX reader snapshots. Invalid updates preserve the entire prior CIR. The original implementation indexed cJSON linked lists repeatedly, parsed under a shared mutex, and returned a shared buffer another reader could overwrite. Offline tests checked concurrent snapshot isolation, invalid-update rejection, real GUI-client ACKs, and bit-exact CUDA results for a48-tap unit CIR. A GPU pinned-memory experiment did not improve hardware timing and was removed from the active build.

## GUI and statistics fixes

- Remove the forced no-MPS GUI environment; gNB and GUI must share one private MPS server.
- Separate MPS service and gNB auxiliary threads, retaining L1/RU/worker RR97 and assigned CPUs.
- Fix a paused initial scene whose CIR rebuild could be skipped by throttling: compute once at startup, while default CIR sending/playback remains paused.
- Group statistics by actual RNTI so reattachments do not merge multiple contexts labeled `UE 0` into one curve.
- Retain compact panels, empty axes, and waiting status during interruptions. BLER axis labels explicitly identify MAC-filtered values.
- Clearly label normalized taps and added-noise behavior. Default GUI mode uses unit-power taps and zero added noise; later `gui --with-noise --send-cir` support forwards GUI noise and starts updates automatically. E2 reports gNB UL PUSCH scheduler-side SNR, not UE DL SINR, and need not track path gain monotonically.

## Validation and evidence

Initial tuning passed 20/20 radio pings and actual MPS membership checks. The first real GUI/CIR run passed 70/70 pings and 69/69 CIR ACKs but recorded five underflows and 1221 late markers, so timing acceptance failed. Further separation of MPS and gNB auxiliary threads gave70/70 pings without new UHD errors for GUI display alone. That run sent no CIR and was not counted as dynamic-CIR acceptance. Later actual sending still failed; the pinned-memory trial also failed to improve timing and was not retained.

After the CIR-loader fix, the real dynamic-CIR test at 21:06:04-21:06:54 UTC on December 1, 2026 passed:45 seconds of GUI operation,69/69 CIR ACKs,70/70 radio pings, and zero new UHD late/underflow, RX overflow, or UL failure events. The actual MPS server held both gNB and GUI PIDs; the GUI ran on CPUs10-12. Subsequent `run verify` passed RF readbacks, library maps, fresh E2 statistics, and 3/3 radio pings. Results are in local `validation/rt-mps/`. The validation GUI was then closed and unit CIR restored; gNB/core/UE/MPS remained online at that test endpoint.

High UL first-transmission BLER remained unresolved. Historical native B01 CPU and migrated CPU paths were lower, while CUDA LDPC alone already showed higher retransmission ratios without GUI/CIR. High MAC BLER was still visible with the corrected unit-CIR path. Evidence narrows the difference to the CUDA path but does not establish whether the cause is the decoder algorithm, interface, or realtime processing. This timing investigation did not adjust RX gain, noise, or displayed statistics to mask the issue. GUI PUSCH SNR is not decoder SINR, and successful pings do not establish normal first-transmission performance.

`tools/verify_mps_gui.py` opens a real GUI, enables ray-traced CIR updates, and sends radio pings. Passing requires actual CIR ACKs, common MPS membership, and no new UHD markers/overflow/UL failure. It closes its validation GUI and restores unit CIR afterward. It is an explicit hardware-validation tool and is not run automatically by normal GUI startup.

## Rollback and UL traffic

After `run stop`, the original accepted `run start --stage unit-cir --count 20` uses the original binary/file CIR path. To retain E2 with original B01 timing, use `run start --stats --baseline-timing --stage unit-cir --count 20`; that reference does not start a GUI. `--stats --legacy-cir-loader` retains newer timing/MPS while selecting the original CIR loader for diagnosis.

Read the current UE address after every reconnection:

```bash
# Keep the server running in one terminal.
docker exec -it oai-b210-rm500q-oai-ext-dn-1 iperf3 -s -p 5203

# Separate terminal at the workspace root.
UE_IP=$(python3 -c 'import json; print(json.load(open("config/b01-rm500q/secrets/qmi-session.json"))["address"].split("/")[0])')
ip route get 192.168.79.135 from "$UE_IP"
iperf3 -c 192.168.79.135 -p 5203 -B "$UE_IP" -t 30 -i 1
```

The route must use the current modem interface. GUI DRB rate and iperf application throughput measure different layers.
