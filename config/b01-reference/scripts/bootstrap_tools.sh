#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Private extraction only; no apt install, ldconfig, /usr changes, or unrelated workspace edits.
mkdir -p tools/debs tools/local logs
fetch() {
  local name=$1 url=$2 sha=$3
  if [[ ! -d tools/$name/.git ]]; then
    git init -q "tools/$name"
    git -C "tools/$name" remote add origin "$url"
    git -C "tools/$name" fetch --depth 1 origin "$sha"
    git -C "tools/$name" checkout --detach FETCH_HEAD
  fi
  [[ $(git -C "tools/$name" rev-parse HEAD) == "$sha" ]] || { echo "Unexpected dependency revision: $name" >&2; exit 1; }
}
fetch simde https://github.com/simd-everywhere/simde-no-tests.git c7f26b73ba8e874b95c2cec2b497826ad2188f68
fetch asn1c-src https://github.com/mouse07410/asn1c.git 940dd5fa9f3917913fd487b13dfddfacd0ded06e
(
cd tools/debs
if ! compgen -G '*.deb' >/dev/null; then
 apt-get download libtool libblas-dev liblapack-dev liblapacke-dev liblapacke libtmglib3 libcap-dev
fi
for f in *.deb; do dpkg-deb -x "$f" ../local; done
sha256sum ./*.deb > ../../results/dependency-archives.sha256
)
"$ROOT/.venv/bin/python" tools/relocate_dependencies.py
if [[ ! -x tools/asn1c/bin/asn1c ]]; then
  export ACLOCAL_PATH="$ROOT/tools/local/usr/share/aclocal"
  export PATH="$ROOT/tools/local/usr/bin:$PATH"
  (cd tools/asn1c-src; autoreconf -iv; CFLAGS='-O2 -fno-strict-aliasing' ./configure --prefix="$ROOT/tools/asn1c"; make -j"${JOBS:-10}"; make install) > logs/asn1c-bootstrap.log 2>&1
fi

