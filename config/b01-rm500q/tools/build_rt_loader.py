#!/usr/bin/env python3
"""Build the isolated RT CIR loader; preserve original RAN and CUDA binaries."""
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]
ORIGINAL=ROOT/'build/ran-e2'
OUTPUT=ROOT/'build/ran-rt'
SOURCE=ROOT/'build/source-rt-plugins'
NAME='plugins/channel_emulation/zmq_loader/src/cir_zmq.c'


def main():
    if OUTPUT.exists():raise ValueError('RT output exists; refusing to overwrite')
    SOURCE.mkdir(parents=True,exist_ok=True)
    # Reconstruct from the unchanged reviewed source and tracked patch.
    original=ROOT/'build/source-e2'/NAME
    patched=SOURCE/'cir_zmq.c'
    subprocess.run(['patch','--quiet','-o',str(patched),str(original),str(ROOT/'patches/cir-zmq-realtime.patch')],check=True)
    OUTPUT.mkdir(parents=True)
    (OUTPUT/'nr-softmodem').symlink_to(ORIGINAL/'nr-softmodem')
    for path in ORIGINAL.glob('*.so'):shutil.copyfile(path,OUTPUT/path.name)
    commands=subprocess.check_output(['ninja','-C',str(ORIGINAL),'-t','commands','cir_zmq'],text=True).splitlines()
    compile_args=[shlex.split(line) for line in commands if ' -c ' in line and line.rstrip().endswith(NAME)]
    if len(compile_args)!=1:raise ValueError('Unexpected cached CIR compile command')
    args=compile_args[0];old_object=args[args.index('-o')+1];new_object=OUTPUT/'cir_zmq.o'
    args.insert(1,'-I'+str(original.parent))
    args[args.index(str(original))]=str(patched);args[args.index('-o')+1]=str(new_object)
    for flag in ['-MF','-MT']:
        if flag in args:args[args.index(flag)+1]=str(new_object)+('.d' if flag=='-MF' else '')
    subprocess.run(args,cwd=ORIGINAL,check=True)
    args=shlex.split(commands[-1])
    while args and args[0] in [':','&&']:args.pop(0)
    while args and args[-1] in [':','&&']:args.pop()
    if any(x in ['&&',';','|'] for x in args):raise ValueError('Unexpected cached link syntax')
    args[args.index(old_object)]=str(new_object);args[args.index('-o')+1]=str(OUTPUT/'libcir_zmq.so')
    subprocess.run(args,cwd=ORIGINAL,check=True)
    paths=[OUTPUT/'nr-softmodem',*sorted(OUTPUT.glob('*.so'))]
    record={'base_binary_unchanged':True,'GPU_plugins_unchanged':True,'cuda':'13.0',
            'change':'CIR loader linear parsing outside lock, PI short publish, per-thread snapshots',
            'patch_sha256':hashlib.sha256((ROOT/'patches/cir-zmq-realtime.patch').read_bytes()).hexdigest(),
            'sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
    (ROOT/'rt-software.lock.json').write_text(json.dumps(record,indent=2)+'\n')
    print('Built isolated RT CIR loader; original RAN/CUDA/driver artifacts unchanged.')


if __name__=='__main__':main()
