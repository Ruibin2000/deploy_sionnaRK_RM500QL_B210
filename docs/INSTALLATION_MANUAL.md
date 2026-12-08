# Complete installation on a fresh DGX Spark

[Overview](../README.md) · [Operation manual](OPERATION_MANUAL.md) · [Source pins](../references.lock.json) · [Deployment configuration](../config/b01-rm500q/README.md)

This manual installs the workspace on a Spark that has no previous OAI/RK checkout, Python environment, B01 directory, core containers, or subscriber database. It covers host software, Python packages, native OAI/RK/CUDA builds, FlexRIC, USRP access, local SIM configuration, and core provisioning. After installation, use the [operation manual](OPERATION_MANUAL.md) for experiments.

The target is **native ARM64 DGX Spark/GB10 with a supported DGX OS based on Ubuntu 24.04 and Python 3.12**. Start from the vendor-supported operating system and working NVIDIA driver. This is not an x86, Jetson, or generic ARM installation recipe. The original Spark's native build and experiments have been tested; a complete clean installation and RF acceptance on a second Spark remain unverified.

## 1. Complete Spark first boot and check the host

Finish NVIDIA's [first-boot setup](https://docs.nvidia.com/dgx/dgx-spark/first-boot.html), create an administrator account, configure networking and a local graphical desktop, and apply the supported [DGX OS/component updates](https://docs.nvidia.com/dgx/dgx-spark/os-and-component-update.html). Reboot if requested. Keep the supported Spark driver rather than installing a driver intended for another platform.

```bash
uname -m
cat /etc/os-release
python3 --version
nvidia-smi
command -v nvidia-cuda-mps-control
```

Expect `aarch64`, Ubuntu 24.04, Python 3.12, a visible GB10 GPU, and the MPS control executable. The runtime profile uses Spark CPU IDs 0-19 and checks its core-capacity layout at startup. A local desktop is needed for interactive GUI/RT tests.

Install the basic tools needed to obtain the repository:

```bash
sudo apt-get update
sudo apt-get install -y git ca-certificates curl python3.12 python3.12-venv
```

## 2. Clone the deployment workspace

```bash
git clone https://github.com/Ruibin2000/deploy_sionnaRK_RM500QL_B210.git
cd deploy_sionnaRK_RM500QL_B210
umask 077
export RK_VENV="$PWD/.venv"
```

The workspace can be cloned under your own home directory; it does not require `/home/nyu`. Keep the shell in the checkout root for the remaining commands. `RK_VENV` selects the Python environment; `.venv` is the default used in this installation.

## 3. Prepare CUDA and TensorRT development packages

The **native OAI/RK build explicitly uses CUDA Toolkit 13.0** at `/usr/local/cuda-13.0`; the Python package lock supplies its own framework dependencies. The original Python environment reports PyTorch CUDA 13.2. Native compiler/runtime selection and Python framework package versions are separate parts of this installation.

Check the NVIDIA repository and toolkit availability:

```bash
apt-cache policy cuda-toolkit-13-0 libnvinfer-dev libnvinfer-plugin-dev libnvinfer-bin
```

If these packages have no candidate, configure the matching **Ubuntu 24.04 ARM64/SBSA** NVIDIA repository using the [CUDA Linux installation guide](https://docs.nvidia.com/cuda/cuda-installation-guide-linux/index.html) and [TensorRT Debian installation guide](https://docs.nvidia.com/deeplearning/tensorrt/latest/installing-tensorrt/install-debian.html). DGX OS may already have the required repository. Use ARM64 packages, not an x86-64 or JetPack repository. NVIDIA's TensorRT local-repository method is an alternative when the required version is not present in the network repository.

```bash
sudo apt-get update
sudo apt-get install -y cuda-toolkit-13-0
/usr/local/cuda-13.0/bin/nvcc --version
```

The recorded native TensorRT development packages are `11.5.0.63-1+cuda13.5`; the Python lock pins TensorRT 11.5.0.63. Inspect the available ARM64 package versions before selecting them:

```bash
apt-cache madison libnvinfer-dev libnvinfer-plugin-dev libnvinfer-bin
export TRT_DEB_VERSION=11.5.0.63-1+cuda13.5
sudo apt-get install -y \
  "libnvinfer-dev=$TRT_DEB_VERSION" \
  "libnvinfer-plugin-dev=$TRT_DEB_VERSION" \
  "libnvinfer-bin=$TRT_DEB_VERSION"
dpkg-query -W libnvinfer-dev libnvinfer-plugin-dev libnvinfer-bin
```

If the exact recorded packages are unavailable, obtain the matching NVIDIA repository/package release before continuing. A substituted system TensorRT version is a new configuration requiring separate build validation. Native build scripts continue to select `/usr/local/cuda-13.0/bin/nvcc` explicitly; the TensorRT package suffix does not change that selection.

## 4. Install host build and radio dependencies

The dependency list is maintained in `scripts/bootstrap.py`. Install its non-TensorRT packages after selecting the NVIDIA packages above:

```bash
mapfile -t RK_APT_PACKAGES < <(/usr/bin/python3 - <<'PY'
import sys
sys.path.insert(0, 'scripts')
from bootstrap import APT
for name in APT:
    if not name.startswith('libnvinfer'):
        print(name)
PY
)
sudo apt-get install -y "${RK_APT_PACKAGES[@]}"
```

This installs the GCC/build tools, CMake/Ninja, stock UHD, libconfig, SCTP, ZeroMQ/cJSON, SWIG/SQLite, development libraries, graphics headers, iperf3, `qmicli`, and stock system Python modules needed by the native lifecycle. Python GUI/framework dependencies are installed separately in section 7.

Verify the **stock** UHD installation rather than an unrelated `/usr/local` copy:

```bash
pkg-config --modversion /usr/lib/aarch64-linux-gnu/pkgconfig/uhd.pc
dpkg-query -W libuhd-dev uhd-host
```

The build requires UHD 4.6. The original host used `4.6.0.0+ds1-5.1ubuntu0.24.04.1`; the runtime readback checks include that recorded version. A different UHD package/version needs explicit compatibility review rather than bypassing the check.

## 5. Prepare Docker and device permissions

Check the existing Spark Docker installation first:

```bash
docker --version
docker compose version
```

If Docker is absent, install the Ubuntu Engine/Compose packages used by the bootstrap fallback:

```bash
sudo apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
```

If Docker Engine is already installed from another supported source, retain it and install its matching Compose v2 plugin as described in the [Docker Ubuntu guide](https://docs.docker.com/engine/install/ubuntu/). Do not install conflicting Engine packages over an existing installation. Spark's factory container setup is documented in [NVIDIA Container Runtime for Docker](https://docs.nvidia.com/dgx/dgx-spark/nvidia-container-runtime-for-docker.html).

Grant the experiment account Docker access and access to the modem's serial ports:

```bash
sudo usermod -aG docker,dialout "$USER"
```

Log out and back in so the group membership applies, then return to the checkout and select the same `RK_VENV`. Verify Docker access without sudo:

```bash
docker info
docker compose version
```

The Docker account is used by the core and scoped QMI/capability helpers. See Docker's [non-root account instructions](https://docs.docker.com/engine/install/linux-postinstall/). The gNB and RK CUDA CE run natively; the core runs in Docker. The launcher manages its private same-UID MPS instance at experiment startup, so no global MPS daemon is needed during installation.

## 6. Prepare the B210 and Quectel USB devices

Connect the B210 over USB 3 and connect the RM500Q-GL's USB/QMI interface. Use the recorded RF arrangement with the actual antenna ports and attenuation; populate its local RF record in section 8 before enabling RF.

Download the stock UHD B2xx images into the directory used by the launcher:

```bash
sudo /usr/bin/uhd_images_downloader --types b2xx --install-location /usr/share/uhd/images
test -f /usr/share/uhd/images/usrp_b210_fpga.bin
sudo udevadm control --reload-rules
```

The `uhd-host` package supplies USRP udev rules. Reconnect the devices after installing rules/group permissions. Discover the B210 with the stock tools:

```bash
/usr/bin/uhd_find_devices --args type=b200
lsusb -t
ls -l /dev/serial/by-id/usb-Quectel_RM500Q-GL_*-if02-port0
```

Record the actual B210 serial and confirm a USB 3 link. Expect exactly one target RM500Q primary AT interface and a QMI controller/network interface. The runtime discovers their actual names from USB identity instead of assuming fixed ttyUSB/cdc-wdm/wwan numbers.

```bash
export B210_SERIAL=YOUR_B210_SERIAL
```

Replace the placeholder with the device's alphanumeric serial. Do not run a second gNB or a capture program that owns the same USRP.

## 7. Install the Python environment

Create a new Python 3.12 environment. Choose an unused directory for a clean installation:

```bash
export RK_VENV="$PWD/.venv"
python3.12 -m venv "$RK_VENV"
source "$RK_VENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r requirements.lock.txt
python -m pip check
```

This installs Sionna, Sionna RT, the pinned RT GUI commit, PyTorch, Mitsuba/Dr.Jit, TensorRT Python packages, and related dependencies. **It does not install the OAI gNB or native RK/FlexRIC libraries into the venv.** Those are compiled in section 9. Keep `RK_VENV` set in every subsequent terminal, including terminals used for the GUI and E2 statistics.

## 8. Enter local SIM RF and modem configuration

```bash
./scripts/rk setup --init-local
```

Edit these ignored files locally:

```bash
nano config/b01-rm500q/secrets/sim_credentials.env
nano config/b01-rm500q/secrets/rf_safety.json
chmod 700 config/b01-rm500q/secrets
chmod 600 config/b01-rm500q/secrets/sim_credentials.env config/b01-rm500q/secrets/rf_safety.json
```

The SIM file needs the actual IMSI, MCC/MNC and length, K, OPC, authentication AMF, DNN, and slice values supplied for the test SIM. `OP_TYPE=OPC` and `AUTH_ALGORITHM=MILENAGE` are required by the provisioner. No subscriber secret is supplied by this public repository.

The current radio/modem/E2 checks target this reference profile:

| Item | Required reference setting |
| --- | --- |
| PLMN | MCC001 / MNC01, MNC length2 |
| DNN / slice | `oai` / SST1, no SD |
| SIM authentication | MILENAGE / OPC; reference authentication AMF8000 |
| Modem | RM500Q-GL, firmware RM500QGLABR13A03M4G |
| MBN | ROW_Commercial selected and active; AutoSel0 |
| Network preference | NR5G, n78, nr5g_disable_mode0 |
| PDP context | Single CID1, IP, APN `oai` |
| Cell lock | PCI0 / SSB ARFCN639936 / SCS30 / band78 |
| B210 | Actual serial, USB3, A:A, internal clock/time |

Use a lab SIM compatible with this profile. Setup can render some SIM fields, but the modem and E2 identity guards still enforce the reference deployment. Another PLMN, DNN, modem firmware, or radio profile requires reviewed configuration/code changes. This manual does not program a SIM or flash modem firmware.

Complete `rf_safety.json` with the actual B210 serial, RF ports, attenuation/link budget, and applicable setup confirmations. The supplied file deliberately contains unconfirmed fields; do not copy assumed measurements into it. Native RF startup remains gated until the existing profile checks pass.

## 9. Fetch sources and compile OAI RK and FlexRIC

Inspect the planned stages, then run the build with the host packages already installed:

```bash
./scripts/rk setup --plan
set -o pipefail
mkdir -p config/b01-rm500q/logs
./scripts/rk setup --usrp-serial "$B210_SERIAL" 2>&1 | tee config/b01-rm500q/logs/installation.log
```

This command performs the native installation, including:

1. Obtain pinned official RK, OAI, FlexRIC, and core-reference sources.
2. Create a local B01-compatible dependency/reference tree on the new host.
3. Fetch/build the pinned ASN1C compiler and SIMDe headers, with private dependency extraction.
4. Render the host's B210 serial, radio/E2 library paths, and RIC database path.
5. Archive OAI v2.4.0, apply the workspace's RK backport/plugin patches and overlays, and check plugin snapshot hashes.
6. Build the native OAI gNB and RK libraries, including CUDA LDPC and CUDA channel emulation.
7. Prepare the separate E2 source/SDK adapters; build/install FlexRIC RIC, SM libraries, and Python SDK; build the E2-enabled gNB.
8. Build the corrected CPU CIR loader for the realtime path and retain the CUDA artifacts.
9. Record host-specific software hashes and set the two gNB binaries' `cap_sys_nice,cap_ipc_lock=ep` file capabilities, using sudo if needed.

The public source pins are:

| Source | Commit |
| --- | --- |
| Official Sionna RK | `37ef3311e9a6ccb5f1ecd4df2cba970917539a86` |
| OAI v2.4.0 | `91e7030cf8adefce502f0701fb7aaa1d512379df` |
| FlexRIC | `1f571c18b81deeb627ffce1102fea3f9da3f62a7` |
| OAI CN5G reference | `3beb7e3582ada946f230bf4271673733eb1c4818` |

URLs and paths are authoritative in [references.lock.json](../references.lock.json). The reference and build outputs are local and Git-ignored:

| Path | Installed content |
| --- | --- |
| `references/sionna-rk/` | Official RK reference checkout |
| `references/flexric/` | Pinned FlexRIC reference |
| `references/oai-b01/` | New host's B01-compatible source, build dependencies, and core configuration |
| `config/b01-rm500q/build/source*/` | Independent adapted OAI/plugin trees |
| `config/b01-rm500q/build/ran/` | Initial native OAI/RK build |
| `config/b01-rm500q/build/ran-e2/` | E2-enabled native OAI/RK build |
| `config/b01-rm500q/build/ran-rt/` | Runtime gNB link, CUDA plugins, and corrected CIR loader |
| `config/b01-rm500q/build/e2-install/` | FlexRIC RIC and SM libraries |
| `config/b01-rm500q/build/flexric-e2/examples/xApp/python3/` | Native Python 3.12 FlexRIC SDK |
| `config/b01-rm500q/local/` | Host-specific software locks and deployment manifest |

On the original machine, `references/oai-b01` instead points at the independently frozen Native B01 and is reused read-only. A fresh Spark builds its own compatible reference and does not need that machine's private directory or compiled files.

## 10. Verify the software installation without RF

```bash
./scripts/rk setup --check
./scripts/rk check-env --sdk
./scripts/rk check-env --sdk --gpu
./scripts/rk python -m unittest discover -s tests -v
PYTHONPATH=config/b01-rm500q/tools ./scripts/rk python -m unittest discover -s config/b01-rm500q/tools -p 'test_*.py'
./scripts/rk python config/b01-rm500q/tools/test_native_cir_snapshot.py
./scripts/rk verify
```

Expect matching Python package versions/GUI commit, a successful native FlexRIC SDK import, working PyTorch and Mitsuba/Dr.Jit CUDA checks, passing offline tests, and successful software/file verification. The native CIR test needs all gNBs stopped and port5555 free. An offline `verify` explicitly states that live radio acceptance was not checked.

Inspect the native binaries and UHD linkage if a build or loader check fails:

```bash
getcap config/b01-rm500q/build/ran/nr-softmodem config/b01-rm500q/build/ran-e2/nr-softmodem
ldd config/b01-rm500q/build/ran-rt/liboai_usrpdevif.so
readlink -f config/b01-rm500q/build/ran-rt/nr-softmodem
```

Expect the two file capabilities, stock `libuhd.so.4.6.0`, no missing libraries, and the realtime gNB link resolving to the separate E2 binary. Do not remove hash checks to bypass a failed build.

Audit the connected modem profile without starting gNB RF:

```bash
./scripts/rk run modem-audit
```

Review its identity/firmware, MBN, network preference, PDP context, and cell-lock readbacks against section 8. The lifecycle expects the compatible Quectel configuration and manages CFUN/attachment during operation; it does not repair an arbitrary modem firmware/MBN setup.

## 11. Install and provision the nine-service core

Only on the newly prepared workspace reference:

```bash
./scripts/rk provision
```

Provisioning reads the private SIM file, generates local database passwords, renders the core configuration, pulls the digest-pinned ARM64 images, creates the named database volume, starts the core, and adds/updates the actual subscriber. Repeated subscriber updates preserve the database SQN. The command reloads core network functions and waits for readiness; it does not start the gNB or change the SIM.

```bash
docker compose -p oai-b210-rm500q -f references/oai-b01/configs/core/compose.yaml ps
./scripts/rk verify
```

Expect MySQL, NRF, UDR, UDM, AUSF, AMF, SMF, UPF, and ext-DN ready. Image names/digests are in `config/b01-rm500q/images.lock.json`. The reference core uses bridge `oai-b210-core`, subnet192.168.79.128/26, ext-DN192.168.79.135, and UE pool12.79.0.0/24. These networks must be available on the new host.

The original frozen-B01 machine already has its subscriber/core and rejects this new-host provisioning path. Keep its existing containers, credentials, and volumes.

## 12. Installation handoff

Installation is ready for operational acceptance when host checks, Python/GPU/SDK checks, native software locks, modem-profile audit, and nine-service core readiness have passed. Use the [operation manual](OPERATION_MANUAL.md) next for real Quectel attachment, unit-CIR traffic, realtime multipath, added noise, and shutdown.

Build/import success does not establish RF performance. The original 24.5 Mbit/s UL reference used unit CIR and zero added noise; sustained noisy-GUI stability and complete second-Spark acceptance remain separate tests. Record new-host results rather than inheriting the original machine's radio acceptance.

## Recreate only Python on an already installed Spark

Use this path when native OAI/RK/FlexRIC and the core are already installed. Stop the experiment using the operation manual, then choose a new environment directory:

```bash
export RK_VENV="$PWD/.venvs/rk-validation"
python3.12 -m venv "$RK_VENV"
source "$RK_VENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r requirements.lock.txt
python -m pip check
./scripts/rk check-env --sdk --gpu
./scripts/rk verify
```

This recreates Python dependencies against the existing native build. It does not require host package installation, native recompilation, or core provisioning. Keep the original environment and select the new directory with `RK_VENV` in each runtime terminal, then return to the [operation manual](OPERATION_MANUAL.md).

## Installation troubleshooting

| Failure | Check |
| --- | --- |
| No CUDA13.0/TensorRT package candidate | Correct NVIDIA Ubuntu24.04 ARM64/SBSA repository and exact recorded package availability |
| Docker permission denied | Docker service, account group membership, and a new login after changing groups |
| B210 permission or discovery failure | Stock UHD tools/images, packaged udev rules, USB3 link, and another process owning the device |
| No Quectel primary AT/QMI interface | USB enumeration, modem USB mode, dialout membership, and compatible firmware/profile |
| Python lock/SDK import failure | Python3.12, selected `RK_VENV`, complete pinned package installation, and native SDK build output |
| Configure or compile failure | First error in `logs/installation.log`, ASN1C/SIMDe dependencies, TensorRT headers, and explicit CUDA13.0 compiler |
| Reference mismatch or partial source directory | Inspect the failed stage and retain its log; preparation refuses existing/changed source trees rather than resetting them |
| Software hash failure | Correct host-local locks and completed build stages; review/rebuild the changed component explicitly |
| Core health failure | Private SIM/core configuration, image pull/platform, network conflicts, and NF logs; retain the database volume |

Run hardware acceptance from the operation manual only after installation errors are resolved. The installation procedure has been reviewed against repository scripts and offline checks; it has not been executed end to end on a clean second Spark.
