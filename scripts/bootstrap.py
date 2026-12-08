#!/usr/bin/env python3
"""Rebuild a deployment from public sources; never starts RF or changes a SIM."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT/'config/b01-rm500q'
REF = ROOT/'references/oai-b01'
PINS = json.loads((ROOT/'references.lock.json').read_text())
NAME = 'RK-RX45-SNR25-20261208'
sys.path.insert(0,str(PROFILE/'tools'))
from workspace_paths import venv_directory
APT = ['build-essential','cmake','ninja-build','git','pkg-config','autoconf','automake',
       'libtool','python3-dev','python3-venv','python3-yaml','python3-serial','python3-zmq',
       'libuhd-dev','uhd-host','libconfig-dev','libsctp-dev','libcjson-dev','libzmq3-dev',
       'libssl-dev','libfftw3-dev','libboost-all-dev','libsqlite3-dev','swig','sqlite3',
       'libncurses-dev','libreadline-dev','libblas-dev','liblapack-dev','liblapacke-dev',
       'libcap-dev','libcap2-bin','libusb-1.0-0-dev','libudev-dev','libx11-dev',
       'libxrandr-dev','libxinerama-dev','libxcursor-dev','libxi-dev','libgl1-mesa-dev',
       'iperf3','iproute2','psmisc','libqmi-utils','libnvinfer-dev','libnvinfer-plugin-dev']


def run(argv, **kwargs):
    return subprocess.run(list(map(str,argv)),check=True,**kwargs)


def output(argv):
    return subprocess.check_output(list(map(str,argv)),text=True).strip()


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def write_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2)+'\n')


def fetch(name):
    pin=PINS[name];path=ROOT/pin['path']
    if path.exists():
        if output(['git','-C',path,'rev-parse','HEAD'])!=pin['commit']:
            raise ValueError(f'{name}: existing reference differs from its pin; refusing to reset it')
        if output(['git','-C',path,'status','--porcelain','--untracked-files=no']):
            raise ValueError(f'{name}: reference has local changes; refusing to overwrite it')
        return
    path.mkdir(parents=True)
    run(['git','init','-q',path])
    run(['git','-C',path,'remote','add','origin',pin['url']])
    run(['git','-C',path,'fetch','--depth','1','origin',pin['commit']])
    run(['git','-C',path,'checkout','--detach','FETCH_HEAD'])


def preflight():
    errors=[]
    if platform.machine()!='aarch64':errors.append('native aarch64 Spark is required')
    for command in ('git','cmake','ninja','pkg-config','docker','swig','qmicli','getcap','nvidia-cuda-mps-control'):
        if not shutil.which(command):errors.append('missing command: '+command)
    nvcc=Path('/usr/local/cuda-13.0/bin/nvcc')
    if not nvcc.exists():errors.append('CUDA 13.0 toolkit is required at /usr/local/cuda-13.0')
    try:
        # A vendor /usr/local UHD may appear first in pkg-config. The native
        # build explicitly uses Ubuntu's stock 4.6 headers and library.
        version=output(['pkg-config','--modversion','/usr/lib/aarch64-linux-gnu/pkgconfig/uhd.pc'])
        if not version.startswith('4.6.'):errors.append('stock UHD 4.6 is required; found '+version)
    except (FileNotFoundError,subprocess.CalledProcessError):errors.append('UHD development package is missing')
    try:output(['docker','compose','version'])
    except (FileNotFoundError,subprocess.CalledProcessError):errors.append('Docker Compose v2 is required')
    if errors:raise ValueError('\n'.join(errors))


def initialize_private():
    private=PROFILE/'secrets';private.mkdir(mode=0o700,exist_ok=True)
    for source,name in [('sim_credentials.env.example','sim_credentials.env'),('rf_safety.example.json','rf_safety.json')]:
        dest=private/name
        if not dest.exists():shutil.copyfile(PROFILE/source,dest);dest.chmod(0o600)
    for name in ('build','logs','results'): (PROFILE/name).mkdir(exist_ok=True)


def render_configs(serial):
    base=PROFILE/'gnb.conf'
    text,n=re.subn(r'(sdr_addrs\s*=\s*"[^"\n]*serial=)[^,"\n]+',lambda m:m[1]+serial,base.read_text())
    if n!=1:raise ValueError('Unexpected B210 serial configuration')
    private=PROFILE/'secrets/sim_credentials.env'
    values=dict(line.split('=',1) for line in private.read_text().splitlines() if '=' in line and not line.lstrip().startswith('#'))
    mcc,mnc=values.get('MCC',''),values.get('MNC','')
    if re.fullmatch(r'\d{3}',mcc) and re.fullmatch(r'\d{2,3}',mnc):
        for key,value in [('mcc',mcc),('mnc',mnc),('mnc_length',str(len(mnc)))]:
            text=re.sub(r'(\b'+key+r'\s*=\s*)\d+',lambda m:m[1]+value,text)
    base.write_text(text)
    (PROFILE/'gnb.e2.conf').write_text(text+'\ne2_agent = { near_ric_ip_addr = "127.0.0.1"; sm_dir = "'+str(PROFILE/'build/e2-install/lib/flexric')+'/"; };\n')
    sys.path.insert(0,str(PROFILE/'tools'))
    import realtime_profile
    for settings,path in realtime_profile.TUNED_CONFIGS.items():path.write_bytes(realtime_profile.configuration(*settings))
    config=PROFILE/'flexric.conf'
    config.write_text(re.sub(r'(?m)^(DB_DIR\s*=).*$',lambda m:m[1]+' '+str(PROFILE/'logs/e2-db')+'/',config.read_text()))


def prepare_reference():
    if REF.exists():
        if (REF/'workspace-reference.json').exists():return True
        # The current host points at the independently frozen B01: read only.
        if not (REF/'baselines/B01/manifest.json').exists():raise ValueError('Existing B01 reference is incomplete')
        return False
    shutil.copytree(ROOT/'config/b01-reference',REF)
    write_json(REF/'workspace-reference.json',{'managed_by':'Sionna_RK_workspace'})
    for name in ('logs','results','secrets','configs/gnb'): (REF/name).mkdir(parents=True,exist_ok=True)
    (REF/'.venv').symlink_to(venv_directory(),target_is_directory=True)
    (REF/'secrets').rmdir();(REF/'secrets').symlink_to(PROFILE/'secrets',target_is_directory=True)
    return True


def reference_manifest():
    config=REF/'configs/gnb/gnb.official106.3600.b210.conf'
    shutil.copyfile(PROFILE/'gnb.conf',config)
    files=['configs/gnb/gnb.official106.3600.b210.conf','configs/core/compose.yaml',
           'configs/core/core-config.template.yaml','configs/core/images.lock.json']
    write_json(REF/'baselines/B01/manifest.json',{
        'baseline':'B01-compatible source reference',
        'scope':'Provisioned on this host; original B01 hardware acceptance is not inherited',
        'source_commits':{k:v['commit'] for k,v in PINS.items()},
        'sha256':{name:sha(REF/name) for name in files}})


def capture_lock(name):
    data=json.loads((PROFILE/name).read_text())
    for key in data['sha256']:
        path=Path(key) if Path(key).is_absolute() else ((PROFILE if name=='rt-software.lock.json' else ROOT)/key)
        data['sha256'][key]=sha(path)
    write_json(PROFILE/'local'/name,data)


def freeze_host():
    source=PROFILE/'baselines'/NAME/'manifest.json'
    manifest=json.loads(source.read_text())
    manifest['created_local']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    manifest['deployment_root']=str(ROOT)
    manifest['host']=platform.node()
    for name in manifest['sha256']:
        # The software locks are per host; immutable historical evidence is shared.
        local=PROFILE/'local'/name
        path=local if name in ('software.lock.json','e2-software.lock.json','rt-software.lock.json') and local.exists() else PROFILE/name
        manifest['sha256'][name]=sha(path)
    write_json(PROFILE/'local/baseline-manifest.json',manifest)


def build(serial):
    if subprocess.run(['pgrep','-x','nr-softmodem'],capture_output=True).returncode==0:
        raise ValueError('Stop the radio experiment before changing build/configuration files')
    initialize_private()
    for name in ('sionna-rk','flexric'):fetch(name)
    new_reference=prepare_reference()
    fetch('openairinterface5g')
    if new_reference:fetch('oai-cn5g-fed')
    python=venv_directory()/'bin/python'
    if not python.exists():
        run([sys.executable,'-m','venv',venv_directory()])
        run([python,'-m','pip','install','--upgrade','pip'])
        run([python,'-m','pip','install','-r',ROOT/'requirements.lock.txt'])
    if new_reference:
        run(['bash',REF/'scripts/bootstrap_tools.sh'],cwd=REF)
        include=REF/'tools/stock-uhd/include';include.mkdir(parents=True,exist_ok=True)
        if not (include/'uhd').exists():(include/'uhd').symlink_to('/usr/include/uhd',target_is_directory=True)
    render_configs(serial)
    if new_reference:reference_manifest()
    env=dict(os.environ,RK_B01_BASELINE=str(REF.resolve()))
    source=PROFILE/'build/source'
    if not source.exists():run([sys.executable,PROFILE/'tools/prepare_source.py'],env=env)
    if not (PROFILE/'build/ran/nr-softmodem').exists():run(['bash',PROFILE/'build.sh'],env=env)
    capture_lock('software.lock.json')
    if not (PROFILE/'build/source-e2').exists():run([sys.executable,PROFILE/'tools/prepare_e2.py'],env=env)
    if not (PROFILE/'build/e2-install/bin/nearRT-RIC').exists():run(['bash',PROFILE/'build-flexric.sh'],env=env)
    if not (PROFILE/'build/ran-e2/nr-softmodem').exists():run(['bash',PROFILE/'build-e2.sh'],env=env)
    if not (PROFILE/'build/ran-rt').exists():run([sys.executable,PROFILE/'tools/build_rt_loader.py'],env=env)
    for name in ('e2-software.lock.json','rt-software.lock.json'):capture_lock(name)
    freeze_host()
    for name in ('ran','ran-e2'):
        binary=PROFILE/'build'/name/'nr-softmodem'
        caps=output(['getcap',binary])
        if not all(value in caps for value in ('cap_sys_nice','cap_ipc_lock','=ep')):
            run(['sudo','setcap','cap_sys_nice,cap_ipc_lock=ep',binary])
    print('Software prepared. Fill local SIM/RF files, run scripts/rk provision, then scripts/rk start.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--plan',action='store_true',help='Print stages without changing the host')
    mode.add_argument('--check',action='store_true',help='Check host prerequisites without installing or starting services')
    mode.add_argument('--init-local',action='store_true',help='Create missing private configuration examples only')
    parser.add_argument('--install-system-deps',action='store_true',help='Install Ubuntu build packages before preparing software')
    parser.add_argument('--usrp-serial',help='Explicit B210 serial; required for software preparation')
    args=parser.parse_args()
    if args.plan:
        print(json.dumps({'references':PINS,'stages':['host prerequisites','private config examples','pinned public source references',
             'locked Python environment','B01-compatible build dependencies','OAI/RK and E2 builds','host software hashes',
             'local SIM/core provisioning (separate command)','start radio (separate command)'],
             'RF_started':False,'private_credentials_published':False},indent=2));return
    if args.init_local:initialize_private();print('Missing private examples created; existing files retained.');return
    if args.install_system_deps:
        packages=list(APT)
        if not shutil.which('docker'):
            packages+=['docker.io','docker-compose-v2']
        elif subprocess.run(['docker','compose','version'],capture_output=True).returncode:
            packages+=['docker-compose-v2']
        if not Path('/usr/local/cuda-13.0/bin/nvcc').exists():packages+=['cuda-toolkit-13-0']
        run(['sudo','apt-get','update'])
        run(['sudo','apt-get','install','-y',*packages])
    preflight()
    if args.check:print('Host prerequisites passed; no services or RF started.');return
    if not args.usrp_serial or not re.fullmatch(r'[A-Za-z0-9]+',args.usrp_serial):
        parser.error('supply --usrp-serial from the B210 label or uhd_find_devices')
    build(args.usrp_serial)


if __name__=='__main__':
    os.umask(0o077)
    try:main()
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
