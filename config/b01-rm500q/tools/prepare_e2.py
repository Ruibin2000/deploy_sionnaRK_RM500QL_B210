#!/usr/bin/env python3
"""Prepare separate E2 trees; never reset the validated original RK build."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RK = ROOT.parents[1]


def run(argv):
    subprocess.run(argv, check=True)


def extract(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        stream.extractall(destination, filter='data')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check clean reconstruction in a disposable directory')
    args = parser.parse_args()
    lock = json.loads((ROOT/'e2-source.lock.json').read_text())
    archive = subprocess.check_output(['git', '-C', str(RK/'references/flexric'), 'archive', lock['flexric']])
    if hashlib.sha256(archive).hexdigest() != lock['flexric_archive_sha256']:
        raise ValueError('Pinned FlexRIC archive differs')
    # Read-only verification includes the original source evidence and frozen B01.
    import migrate
    migrate.verify_files(check_private=False)
    temporary = tempfile.TemporaryDirectory(prefix='e2-reconstruction-', dir=ROOT/'build') if args.check else None
    target = Path(temporary.name) if temporary else ROOT/'build'
    try:
        source, sdk = target/'source-e2', target/'flexric-source'
        if source.exists() or sdk.exists():
            raise ValueError('E2 source exists; refusing to overwrite either tree')
        # Copy only the already-reviewed native RK source, not binaries/caches.
        shutil.copytree(ROOT/'build/source', source, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        submodule = source/'openair2/E2AP/flexric'
        if submodule.exists():
            if list(submodule.iterdir()):
                raise ValueError('Original source unexpectedly contains FlexRIC files')
        extract(archive, submodule)
        extract(archive, sdk)
        run(['patch', '-d', str(source), '-p1', '--forward', '-i', str(ROOT/'patches/e2-ran-adapter.patch')])
        run(['patch', '-d', str(sdk), '-p1', '--forward', '-i', str(ROOT/'patches/e2-sdk-config.patch')])
        # In check mode compare every adapted source, including the SWIG ID binding.
        if args.check:
            for tree, current, names in [
                (source, ROOT/'build/source-e2', ['executables/nr-softmodem.c', 'openair2/E2AP/RAN_FUNCTION/CUSTOMIZED/ran_func_mac.c']),
                (sdk, ROOT/'build/flexric-source', ['src/xApp/swig/swig_wrapper.h', 'src/xApp/swig/swig_wrapper.cpp', 'src/xApp/swig/swig_wrapper.i']),
            ]:
                for name in names:
                    if (tree/name).read_bytes() != (current/name).read_bytes():
                        raise ValueError('Reconstructed E2 source differs: '+name)
        print('Pinned E2 source and SDK adapters reconstructed successfully; original build preserved.')
    finally:
        if temporary:
            temporary.cleanup()


if __name__ == '__main__':
    main()
