#!/usr/bin/env bash
set -euo pipefail
umask 077
profile=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
export CCACHE_DIR="$profile/build/ccache"
cmake -S "$profile/build/flexric-source" -B "$profile/build/flexric-e2" -GNinja \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo -DE2AP_VERSION=E2AP_V2 -DKPM_VERSION=KPM_V2_03 \
  -DXAPP_MULTILANGUAGE=ON -DXAPP_DB=SQLITE3_XAPP -DUNIT_TEST=FALSE \
  -DCMAKE_INSTALL_PREFIX="$profile/build/e2-install" \
  -DSM_DIR_PATH="$profile/build/e2-install/lib/flexric" -DNEAR_RIC_INSTALL=TRUE
cmake --build "$profile/build/flexric-e2" --parallel "${JOBS:-10}" \
  --target nearRT-RIC xapp_sdk mac_sm rlc_sm pdcp_sm slice_sm tc_sm gtp_sm kpm_sm rc_sm
cmake --install "$profile/build/flexric-e2"
