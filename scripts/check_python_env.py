#!/usr/bin/env python3
"""Validate selected Python dependencies without starting a modem or radio."""
import argparse
import importlib
import importlib.metadata as metadata
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
PROFILE=ROOT/'config/b01-rm500q'
sys.path.insert(0,str(PROFILE/'tools'))
from workspace_paths import venv_directory


def check(args):
    expected=venv_directory().resolve()
    if Path(sys.prefix).resolve()!=expected:
        raise ValueError('Interpreter does not belong to RK_VENV: '+sys.executable)
    if sys.version_info[:2]!=(3,12):
        raise ValueError('The retained native FlexRIC SDK requires Python 3.12')
    checked=0;failures=[]
    for line in (ROOT/'requirements.lock.txt').read_text().splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        if '==' in line:
            name,version=line.split('==',1)
            try:actual=metadata.version(name)
            except metadata.PackageNotFoundError:
                failures.append(name+': missing');continue
            if actual!=version:failures.append(name+': expected '+version+', found '+actual)
            checked+=1
        elif line.startswith('sionna-rt-gui @ '):
            commit=line.rsplit('@',1)[1]
            try:
                installed=metadata.distribution('sionna-rt-gui')
                direct=json.loads(installed.read_text('direct_url.json') or '{}')
                actual=direct.get('vcs_info',{}).get('commit_id')
                if actual!=commit:failures.append('sionna-rt-gui: installed commit differs from the lock')
                checked+=1
            except metadata.PackageNotFoundError:failures.append('sionna-rt-gui: missing')
    if failures:raise ValueError('\n'.join(failures))
    for name in ('numpy','yaml','zmq','sionna_rt_gui.config','sionna_rt_gui.srk_stats_client'):
        importlib.import_module(name)
    result={'python':sys.executable,'environment':str(expected),'locked_dependencies_checked':checked,
            'GUI_configuration_and_subscriber_imports':'passed','RF_started':False}
    if args.sdk:
        sdk=PROFILE/'build/flexric-e2/examples/xApp/python3'
        if not (sdk/'_xapp_sdk.so').exists():raise ValueError('Build the native FlexRIC SDK before --sdk')
        sys.path.insert(0,str(sdk))
        importlib.import_module('xapp_sdk')
        result['native_FlexRIC_SDK_import']='passed'
    if args.gpu:
        import torch
        import drjit as dr
        import mitsuba as mi
        if not torch.cuda.is_available():raise ValueError('PyTorch cannot access CUDA')
        if not dr.has_backend(dr.JitBackend.CUDA):raise ValueError('Dr.Jit CUDA backend is unavailable')
        data=torch.ones(8,device='cuda')*2
        torch.cuda.synchronize()
        if not bool(torch.all(data==2).item()):raise ValueError('PyTorch CUDA smoke test failed')
        if 'cuda_ad_rgb' not in mi.variants():raise ValueError('Mitsuba cuda_ad_rgb variant is unavailable')
        mi.set_variant('cuda_ad_rgb')
        values=mi.Float([1,2])+1
        dr.eval(values);dr.sync_thread()
        result.update(GPU=torch.cuda.get_device_name(0),torch_CUDA=torch.version.cuda,
                      PyTorch_CUDA_smoke='passed',Mitsuba_DrJit_CUDA_smoke='passed')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk',action='store_true',help='Import the existing native Python 3.12 FlexRIC SDK; no E2 connection')
    parser.add_argument('--gpu',action='store_true',help='Run small PyTorch and Mitsuba/Dr.Jit CUDA tests; no RF or GUI window')
    args=parser.parse_args()
    print(json.dumps(check(args),indent=2))


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,ImportError,RuntimeError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
