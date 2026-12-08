# RK-RX45-SNR25-20261201

The user fixed this RK operating point on December 1, 2026. Native B01 remains an independently frozen reference.

Radio settings are RX45 dB, TX69.75 dB, PUSCH target25 dB, PUCCH target20 dB, P0 -90 dBm, n78 at 3.600 GHz,40 MHz,106 PRBs, and 7DL+S+2UL. The recorded build uses OAI2.4.0, stock UHD4.6, CUDA13.0, E2/FlexRIC/xApp, and private MPS.

`manifest.json` pins key configurations, software locks, and patches and records launcher source hashes. Startup/verification of the45/25 operating point checks key files. `gnb.conf` is the frozen working configuration; `acceptance.json` records 20/20 pings, the user's manual UL receiver result of 24.5 Mbit/s, and its acceptance scope.

The normal noisy-GUI workflow attaches with unit CIR first, then runs `config/b01-rm500q/gui --with-noise --send-cir` in another desktop terminal. Once ready, the GUI automatically sends noisy multipath. The24.5 Mbit/s result used unit CIR and zero added noise; it is not noisy-GUI performance acceptance.

At freeze time, startup instructions were named `cmd_2.md`; this directory retains the historical version as `commands.md`. Current instructions are in the root [operation manual](../../../../docs/OPERATION_MANUAL.md), with detailed GUI instructions in [B01_GUI_commands.md](../../../../docs/B01_GUI_commands.md). A new `--stats` start without gain/target options defaults to 45/25; explicit settings select historical comparisons, while management follows actual process records. The experiment was last observed stopped during the freeze, and the freeze's offline checks did not restart RF. Historical online acceptance and current runtime state are distinct records.

The workspace's English-documentation update translated this README and `commands.md` and refreshed document hash references. Original text/manifests remain in the private archive and Git history; radio configuration, measured results, and binary hash values were retained.
