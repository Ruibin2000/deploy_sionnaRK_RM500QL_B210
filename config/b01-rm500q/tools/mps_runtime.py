"""Profile-owned MPS: same UID, bounded control, proven client membership."""
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

from baseline import ROOT, save, stamp

PIPE = Path('/tmp')/('rk-b01-mps-'+str(os.getuid()))
LOG = ROOT/'logs/mps'
RECORD = ROOT/'logs/mps-process.json'
CONTROL = '/usr/bin/nvidia-cuda-mps-control'


def environment(role, inherit=True):
    env = dict(os.environ) if inherit else {}
    env.update(CUDA_MPS_PIPE_DIRECTORY=str(PIPE), CUDA_MPS_LOG_DIRECTORY=str(LOG),
               CUDA_VISIBLE_DEVICES='0', CUDA_MPS_ACTIVE_THREAD_PERCENTAGE={'gnb':'80','gui':'20'}.get(role,'100'),
               CUDA_MPS_CLIENT_PRIORITY='0')
    if role=='gui':
        env.update(OMP_NUM_THREADS='3', OPENBLAS_NUM_THREADS='3', MKL_NUM_THREADS='3',CUDA_MPS_CLIENT_PRIORITY='1')
    return env


def process(pid):
    try:
        path = Path('/proc')/str(pid)
        args = (path/'cmdline').read_bytes().split(b'\0')
        ticks = (path/'stat').read_text().split(') ',1)[1].split()[19]
        return {'pid':pid,'ticks':ticks,'uid':path.stat().st_uid,'exe':os.fsdecode(args[0])}
    except (OSError,IndexError):
        return None


def owned():
    if not RECORD.exists():
        return None
    row = json.loads(RECORD.read_text())
    if row['pipe'] != str(PIPE):
        raise ValueError('Unexpected MPS ownership record')
    if row['daemon']['uid']!=os.getuid():
        raise ValueError('Recorded MPS belongs to a different UID')
    current=process(row['daemon']['pid'])
    if current == row['daemon']:
        return row
    # Popen can return just before exec replaces the child Python image.
    # Same PID, start ticks, UID and the exact controller executable prove
    # the recorded child completed that transition, rather than PID reuse.
    if current and current['ticks']==row['daemon']['ticks'] and current['uid']==os.getuid() and current['exe']==CONTROL:
        row['daemon']=current
        save('logs/mps-process.json',row)
        return row
    return None


def control(command, timeout=6):
    result = subprocess.run([CONTROL],input=command+'\n',env=environment('control'),
                            capture_output=True,text=True,timeout=timeout)
    if result.returncode or any(x in result.stdout.lower() for x in ['server not found','unknown command','invalid command','error']):
        raise ValueError('Private MPS control failed: '+command+' '+result.stdout+result.stderr)
    return result.stdout


def numbers(value):
    return [int(x) for x in re.findall(r'(?m)^\s*(\d+)\s*$',value)]


def clients():
    if not owned():
        raise ValueError('Start this profile with --stats before launching the GUI; no owned MPS daemon')
    servers = numbers(control('get_server_list'))
    if not servers:
        raise ValueError('Private MPS has no server')
    result = {}
    for pid in servers:
        info = process(pid)
        if not info or info['uid'] != os.getuid() or Path(info['exe']).name!='nvidia-cuda-mps-server':
            raise ValueError('MPS server UID/identity differs from this profile')
        if info not in owned().get('servers',[]):
            raise ValueError('MPS server is not one of the recorded process identities')
        result[str(pid)] = numbers(control('get_client_list '+str(pid)))
    return result


def require_client(pid):
    current = clients()
    if pid not in [value for row in current.values() for value in row]:
        raise ValueError('Process '+str(pid)+' did not join this profile MPS; restart gNB before GUI')
    return current


def place_server_threads():
    from realtime_profile import MPS_CPUS
    row=owned()
    if not row:raise ValueError('No owned MPS controller to place')
    for info in [row['daemon'],*row['servers']]:
        if process(info['pid'])!=info:raise ValueError('MPS identity changed during CPU placement')
        for task in (Path('/proc')/str(info['pid'])/'task').iterdir():
            try:os.sched_setaffinity(int(task.name),set(MPS_CPUS))
            except ProcessLookupError:pass


def start():
    if owned():
        place_server_threads()
        clients()
        if not owned().get('probed_utc'):probe()
        return
    PIPE.mkdir(mode=0o700,exist_ok=True)
    if PIPE.is_symlink() or PIPE.stat().st_uid!=os.getuid() or PIPE.stat().st_mode & 0o077:
        raise ValueError('Private MPS pipe must be owned by this UID with mode700')
    LOG.mkdir(mode=0o700,exist_ok=True)
    # Clean only endpoints from an earlier recorded daemon whose identities
    # are gone. Never repair or stop a global/other profile MPS instance.
    if any(PIPE.iterdir()):
        previous = json.loads(RECORD.read_text()) if RECORD.exists() else None
        if not previous or previous.get('pipe')!=str(PIPE):
            raise ValueError('Unowned MPS state in private directory')
        for info in [previous['daemon'],*previous.get('servers',[])]:
            if process(info['pid'])==info:
                raise ValueError('Previous owned MPS process is still alive')
        allowed={'control','control_privileged','control_lock','log','nvidia-cuda-mps-control.pid'}
        for path in PIPE.iterdir():
            info=path.lstat()
            if path.name not in allowed or info.st_uid!=os.getuid() or stat.S_IFMT(info.st_mode) not in [stat.S_IFREG,stat.S_IFSOCK,stat.S_IFIFO]:
                raise ValueError('Unexpected private MPS endpoint: '+path.name)
            path.unlink()
    log=LOG/('control-'+stamp()+'.log')
    with log.open('xb') as stream:
        proc=subprocess.Popen([CONTROL,'-f'],env=environment('control'),stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    row={'pipe':str(PIPE),'daemon':process(proc.pid),'servers':[],'started_utc':stamp(),'log':str(log)}
    save('logs/mps-process.json',row)
    for _ in range(40):
        if proc.poll() is not None:
            raise ValueError('Private MPS controller exited; inspect '+str(log))
        if (PIPE/'control').exists():break
        time.sleep(.1)
    else:raise ValueError('Private MPS controller readiness timeout')
    control('set_default_active_thread_percentage 100')
    control('start_server -uid '+str(os.getuid()),timeout=12)
    servers=numbers(control('get_server_list'))
    if not servers:raise ValueError('Private MPS server failed to start')
    row['servers']=[process(pid) for pid in servers]
    save('logs/mps-process.json',row)
    place_server_threads()
    probe()
    print('Private MPS ready: same UID, CUDA memory round trip passed.',flush=True)


def probe():
    checked=subprocess.run([sys.executable,str(ROOT/'tools/mps_probe.py'),'--require-mps','--timeout','12'],
                           env=environment('gui'),capture_output=True,text=True,timeout=16)
    save('results/mps-probe.json',{'utc':stamp(),'returncode':checked.returncode,'stdout':checked.stdout,'stderr':checked.stderr})
    if checked.returncode or 'MPS_ENABLED=1' not in checked.stdout:
        raise ValueError('Private CUDA/MPS probe failed: '+checked.stdout+checked.stderr)
    row=owned();row['probed_utc']=stamp();save('logs/mps-process.json',row)


def stop():
    row=owned()
    if not row:return
    active=clients()
    if any(active.values()):
        raise ValueError('Private MPS still has clients; close this profile GUI/gNB first: '+str(active))
    control('quit')
    for _ in range(40):
        if not owned():
            print('Private MPS stopped after its clients.',flush=True)
            return
        time.sleep(.1)
    raise ValueError('Private MPS did not exit after quit')


def stop_gui():
    path=ROOT/'logs/gui-process.json'
    if not path.exists():return
    record=json.loads(path.read_text())
    launcher=record.get('launcher')
    if launcher and process(launcher['pid'])==launcher:
        os.kill(launcher['pid'],signal.SIGINT)
        for _ in range(150):
            if process(launcher['pid'])!=launcher:break
            time.sleep(.1)
    for key in ['window','relay']:
        info=record.get(key)
        if info and process(info['pid'])==info:
            os.kill(info['pid'],signal.SIGTERM)
            for _ in range(50):
                if process(info['pid'])!=info:break
                time.sleep(.1)
            else:
                if process(info['pid'])==info:os.kill(info['pid'],signal.SIGKILL)


if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:] == ['start']:start()
    elif sys.argv[1:] == ['stop']:stop()
    elif sys.argv[1:] == ['status']:print(json.dumps({'owner':owned(),'clients':clients() if owned() else {}},indent=2))
    else:raise SystemExit('Usage: mps_runtime.py start|stop|status')
