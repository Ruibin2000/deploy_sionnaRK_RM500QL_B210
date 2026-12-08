"""Own only this profile's private native RIC/xApp processes and artifacts."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time

from baseline import ROOT, save, stamp
from workspace_paths import load_lock, python_executable

RK = ROOT.parents[1]
RIC = ROOT/'build/e2-install/bin/nearRT-RIC'
SM = ROOT/'build/e2-install/lib/flexric'
STATE = ROOT/'logs/e2-services.json'


def verify_lock():
    lock = load_lock('e2-software.lock.json')
    for name, digest in lock['sha256'].items():
        path = RK/name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('E2 artifact changed: '+name)


def state():
    records = json.loads(STATE.read_text()) if STATE.exists() else {}
    result = {}
    for name, row in records.items():
        try:
            current = Path(f'/proc/{row["pid"]}/stat').read_text().split(') ', 1)[1].split()
            cmd = Path(f'/proc/{row["pid"]}/cmdline').read_bytes().split(b'\0')
            if current[19] == row['start_ticks'] and cmd[0] == row['argv'][0].encode() and all(x.encode() in cmd for x in row['argv'][1:]):
                result[name] = row
        except (OSError, IndexError):
            pass
    return result


def spawn(name, argv, env=None):
    records = state()
    if name in records:
        return records[name]
    log = ROOT/'logs'/('e2-'+name+'-'+stamp()+'.private.log')
    with log.open('xb') as stream:
        proc = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    ticks = Path(f'/proc/{proc.pid}/stat').read_text().split(') ', 1)[1].split()[19]
    records[name] = {'pid': proc.pid, 'start_ticks': ticks, 'argv': argv, 'log': str(log), 'utc': stamp()}
    save('logs/e2-services.json', records)
    return records[name]


def ric_start():
    verify_lock()
    (ROOT/'logs/e2-db').mkdir(exist_ok=True, mode=0o700)
    row = spawn('ric', ['/usr/bin/stdbuf', '-oL', str(RIC), '-c', str(ROOT/'flexric.conf'), '-p', str(SM)+'/'])
    # stdbuf execs the RIC, so proc/cmdline changes after startup.
    time.sleep(.2)
    records = json.loads(STATE.read_text())
    records['ric']['argv'] = [str(RIC), '-c', str(ROOT/'flexric.conf'), '-p', str(SM)+'/']
    save('logs/e2-services.json', records)
    for _ in range(50):
        if 'ric' not in state():
            raise ValueError('Owned RIC exited; inspect '+row['log'])
        text = Path(row['log']).read_text(errors='replace')
        if '36421' in text and ('36422' in text or 'nearRT-RIC' in text):
            print('Owned nearRT-RIC ready on loopback; private SM libraries.', flush=True)
            return
        time.sleep(.1)
    print('Owned nearRT-RIC running; E2 setup will verify its readiness.', flush=True)


def xapp_start():
    verify_lock()
    row = spawn('xapp', [str(python_executable()), '-u', str(ROOT/'tools/stats_xapp.py')], dict(os.environ, PYTHONUNBUFFERED='1'))
    for _ in range(150):
        if 'xapp' not in state():
            raise ValueError('Owned xApp exited; inspect '+row['log'])
        if 'B01_STATS subscribed real MAC E2 node' in Path(row['log']).read_text(errors='replace'):
            print('Real E2 MAC xApp publishing localhost:5558.', flush=True)
            return
        time.sleep(.2)
    raise ValueError('xApp real-node subscription timed out')


def stop(name=None):
    for key in ['xapp', 'ric']:
        if name and name != key:
            continue
        row = state().get(key)
        if not row:
            continue
        for sig, attempts in [(signal.SIGINT, 50), (signal.SIGTERM, 20), (signal.SIGKILL, 20)]:
            # Revalidate identity before every signal; never act on a reused PID.
            if state().get(key) != row:
                break
            try:
                os.kill(row['pid'], sig)
            except ProcessLookupError:
                break
            for _ in range(attempts):
                if state().get(key) != row:
                    break
                time.sleep(.1)
        if state().get(key) == row:
            raise ValueError('Owned '+key+' did not exit after bounded termination')
    save('logs/e2-services.json', state())
    print('Owned RIC/xApp stop checked.', flush=True)
