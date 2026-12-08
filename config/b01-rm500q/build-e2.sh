#!/usr/bin/env bash
set -euo pipefail
umask 077
profile=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
baseline=${RK_B01_BASELINE:-$(cd -- "$profile/../../references/oai-b01" && pwd)}
export PKG_CONFIG_PATH="$baseline/tools/local/usr/lib/aarch64-linux-gnu/pkgconfig"
export CPM_SOURCE_CACHE="$baseline/tools/cpm-cache"
export LD_LIBRARY_PATH="$baseline/tools/local/usr/lib/aarch64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cmake -S "$profile/build/source-e2" -B "$profile/build/ran-e2" -GNinja \
  -U 'CUDA_*' -U 'CUDAToolkit_*' \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo -DOAI_USRP=ON -DOAI_SIMU=OFF -DOAI_VRTSIM=OFF -DOAI_RF_EMULATOR=OFF \
  -DASN1C_EXEC="$baseline/tools/asn1c/bin/asn1c" \
  -DUHD_DIR=/usr/lib/aarch64-linux-gnu/cmake/uhd \
  -DUHD_INCLUDE_DIRS:PATH="$baseline/tools/stock-uhd/include" \
  -DUHD_LIBRARIES:FILEPATH=/usr/lib/aarch64-linux-gnu/libuhd.so \
  -DCMAKE_C_FLAGS="-I$baseline/tools -I$baseline/tools/local/usr/include" \
  -DCMAKE_CXX_FLAGS="-I$baseline/tools -I$baseline/tools/local/usr/include" \
  -DCMAKE_EXE_LINKER_FLAGS="-L$baseline/tools/local/usr/lib/aarch64-linux-gnu" \
  -DCMAKE_SHARED_LINKER_FLAGS="-L$baseline/tools/local/usr/lib/aarch64-linux-gnu" \
  -DCCACHE_ACTIVE=OFF -DENABLE_PLUGINS=ON -DENABLE_CUDA=ON \
  -DE2_AGENT=ON -DE2AP_VERSION=E2AP_V2 -DKPM_VERSION=KPM_V2_03 \
  -DSM_DIR_PATH="$profile/build/e2-install/lib/flexric" \
  -DENABLE_DGX_OPTIMIZATIONS=ON -DCMAKE_CUDA_ARCHITECTURES=121 \
  -DCUDAToolkit_ROOT=/usr/local/cuda-13.0 \
  -DCMAKE_BUILD_RPATH=/usr/local/cuda-13.0/lib64 \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda-13.0/bin/nvcc
cmake --build "$profile/build/ran-e2" --parallel "${JOBS:-10}" \
  --target nr-softmodem oai_usrpdevif params_libconfig coding ldpc dfts
ldd "$profile/build/ran-e2/liboai_usrpdevif.so" | tee "$profile/logs/uhd-linkage-e2.log"
grep -q 'libuhd.so.4.6.0' "$profile/logs/uhd-linkage-e2.log"
! grep -q 'libuhd.so.4.8' "$profile/logs/uhd-linkage-e2.log"
