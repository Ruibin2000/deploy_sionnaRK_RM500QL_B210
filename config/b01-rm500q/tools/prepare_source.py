#!/usr/bin/env python3
"""Reconstruct the isolated B01-version RK tree; existing trees are never reset."""
import hashlib
import argparse
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from workspace_paths import B01

ROOT = Path(__file__).resolve().parents[1]
RK = ROOT.parents[1]
SOURCE = ROOT/'build/source'
BASE = '91e7030cf8adefce502f0701fb7aaa1d512379df'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check', action='store_true', help='Reconstruct in a disposable directory and check hashes')
args = parser.parse_args()
temporary = tempfile.TemporaryDirectory(prefix='reconstruction-check-', dir=ROOT/'build') if args.check else None
if temporary:
    SOURCE = Path(temporary.name)/'source'
if SOURCE.exists():
    raise SystemExit('Source already exists; refusing to overwrite. Preserve/move it explicitly before reconstruction.')
SOURCE.mkdir(parents=True)
archive = subprocess.check_output(['git', '-C', str(B01/'repos/openairinterface5g'), 'archive', BASE])
with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
    stream.extractall(SOURCE, filter='data')
subprocess.run(['git', 'init', '-q', str(SOURCE)], check=True)
subprocess.run(['git', '-C', str(SOURCE), 'apply', str(ROOT/'patches/oai-v2.4-rk.patch')], check=True)
shutil.copytree(RK/'references/sionna-rk/plugins', SOURCE/'plugins',
                symlinks=True,
                ignore=shutil.ignore_patterns('build', '__pycache__', '*.log', '*.so', '*.plan', 'results', '.old'))
subprocess.run(['patch', '-d', str(SOURCE/'plugins'), '-p2', '-i', str(ROOT/'patches/rk-plugins.patch')], check=True)
subprocess.run(['patch', '-d', str(SOURCE/'plugins'), '-p1', '-i', str(ROOT/'patches/plugins-evidence.patch')], check=True)
for overlay in (ROOT/'overlays/plugins').rglob('*'):
    if not overlay.is_file():
        continue
    destination = SOURCE/'plugins'/overlay.relative_to(ROOT/'overlays/plugins')
    if destination.is_symlink():
        destination.unlink()
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(overlay,destination)
expected = json.loads((ROOT/'plugins.snapshot.sha256.json').read_text())
for name, digest in expected.items():
    path = SOURCE/'plugins'/name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit('Plugin source snapshot differs: '+name)
print('Reconstructed B01 OAI v2.4.0 with the reviewed RK interface/backport and evidence-only plugin changes.')
if temporary:
    temporary.cleanup()
