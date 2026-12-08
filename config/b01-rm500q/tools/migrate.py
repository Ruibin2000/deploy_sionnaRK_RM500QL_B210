#!/usr/bin/env python3
"""Scoped native RK/B01 lifecycle. Never launches the frozen native B01 gNB."""
import argparse
import datetime
import fcntl
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from baseline import ROOT, at_commands, credentials, redact, rf_gate, run, save, stamp
from workspace_paths import B01, load_lock, usrp_serial, python_executable

RK = ROOT.parents[1]
BUILD = ROOT / 'build/ran'
CONFIG = ROOT / 'gnb.conf'
RX_GAIN_DB = 58.0
CONFIG_SHA = load_lock('software.lock.json')['sha256'].get('config/b01-rm500q/gnb.conf', 'a23183215bd35dfd07ea8613bb80f388e595be0a75da6188296ddaa8384ab501')
GNB_OPTIONS = []
GNB_ENV = {}
GNB_CPUSET = None
CORE = ['docker', 'compose', '-p', 'oai-b210-rm500q', '-f', str(B01/'configs/core/compose.yaml')]
SERVICES = ['mysql', 'oai-nrf', 'oai-udr', 'oai-udm', 'oai-ausf', 'oai-amf', 'oai-smf', 'oai-upf', 'oai-ext-dn']


def checked(cmd, timeout=60, **kwargs):
    result = run(cmd, timeout=timeout, **kwargs)
    if result.returncode:
        raise ValueError(redact(result.stdout + result.stderr))
    return result.stdout


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_files(check_private=True):
    manifest = json.loads((B01/'baselines/B01/manifest.json').read_text())
    for name, digest in manifest['sha256'].items():
        if sha(B01/name) != digest:
            raise ValueError('Frozen B01 file changed: '+name)
    if sha(CONFIG) != CONFIG_SHA:
        raise ValueError('RK radio profile differs from the frozen B01 contract')
    software = load_lock('software.lock.json')
    for name, digest in software['sha256'].items():
        path = Path(name) if Path(name).is_absolute() else RK/name
        if sha(path) != digest:
            raise ValueError('Locked RK software artifact changed: '+name)
    if check_private:
        credentials()
        rf_gate()
    return manifest


def core_records():
    names = ['oai-b210-rm500q-'+s+'-1' for s in SERVICES]
    records = json.loads(checked(['docker', 'inspect', *names]))
    locks = json.loads((ROOT/'images.lock.json').read_text())
    for d, service in zip(records, SERVICES):
        labels = d['Config']['Labels']
        if labels.get('com.docker.compose.project') != 'oai-b210-rm500q' or labels.get('com.docker.compose.service') != service:
            raise ValueError('Unexpected core container ownership')
        expected = json.loads(checked(['docker', 'image', 'inspect', locks[service]]))[0]['Id']
        if d['Image'] != expected:
            raise ValueError('Core image differs from B01 lock: '+service)
    return records


def core_ready():
    return all(d['State']['Running'] and d['State'].get('Health', {}).get('Status') == 'healthy' for d in core_records())


def core_start():
    verify_files()
    rows = core_records()
    for d in rows:
        if not d['State']['Running']:
            checked(['docker', 'start', d['Id']])
        if d['Config']['Labels']['com.docker.compose.service'] == 'mysql':
            for _ in range(60):
                current = json.loads(checked(['docker', 'inspect', d['Id']]))[0]
                if current['State'].get('Health', {}).get('Status') == 'healthy':
                    break
                time.sleep(1)
            else:
                raise ValueError('Existing MySQL volume failed readiness; no reinitialization attempted')
    for _ in range(90):
        if core_ready():
            print('All nine existing B01 core containers healthy; existing database volume reused.')
            return
        time.sleep(1)
    raise ValueError('Core readiness timeout')


def gnb_state():
    path = ROOT/'logs/gnb-process.json'
    if not path.exists():
        return None
    record = json.loads(path.read_text())
    try:
        stat = Path(f'/proc/{record["pid"]}/stat').read_text().split(') ', 1)[1].split()
        cmd = Path(f'/proc/{record["pid"]}/cmdline').read_bytes().split(b'\0')
        if stat[19] == record['start_ticks'] and cmd[0] == str(BUILD/'nr-softmodem').encode() and str(CONFIG).encode() in cmd:
            return record
    except (OSError, IndexError):
        pass
    return None


def gnb_start(stage):
    verify_files()
    if gnb_state():
        raise ValueError('This profile already has a running gNB; stop it explicitly before changing stage')
    if run(['ps', '-C', 'nr-softmodem', '-o', 'pid=']).stdout.strip():
        raise ValueError('Another gNB owns or may own the B210')
    targets = []
    for serial in Path('/sys/bus/usb/devices').glob('*/serial'):
        if serial.read_text().strip() == usrp_serial():
            usb = serial.parent
            if (usb/'idVendor').read_text().strip() != '2500' or float((usb/'speed').read_text()) < 5000:
                raise ValueError('Target B210 USB identity/speed differs from B01')
            targets.append('/dev/bus/usb/'+(usb/'busnum').read_text().strip().zfill(3)+'/'+(usb/'devnum').read_text().strip().zfill(3))
    if len(targets) != 1 or run(['fuser', targets[0]]).stdout.strip():
        raise ValueError('Expected exactly one unowned B210 USB device')
    if not core_ready():
        raise ValueError('All nine B01 core services must be healthy')
    checked(['ip', 'address', 'show', 'dev', 'oai-b210-core'])
    linkage = checked(['ldd', str(BUILD/'liboai_usrpdevif.so')])
    if 'libuhd.so.4.6.0' not in linkage or '4.8.0' in linkage or 'not found' in linkage:
        raise ValueError('RK must link stock UHD 4.6 with no missing dependencies')
    caps = checked(['getcap', str((BUILD/'nr-softmodem').resolve())])
    if not all(x in caps for x in ['cap_sys_nice', 'cap_ipc_lock', '=ep']):
        raise ValueError('Set cap_sys_nice,cap_ipc_lock=ep on this newly built RK executable first')
    argv = [str(BUILD/'nr-softmodem'), '-O', str(CONFIG), '-E', '--continuous-tx']
    if stage in ['ldpc', 'unit-cir', 'live-cir']:
        argv += ['--loader.ldpc.shlibversion', '_cuda']
    if stage == 'unit-cir':
        argv += ['--cir-folder', str(ROOT/'unit-cir')]
    if stage == 'live-cir':
        if checked(['ss', '-H', '-lnt', 'sport = :5555']).strip():
            raise ValueError('Native CIR port 5555 is already occupied; no other process will be stopped')
        argv += ['--cir-zmq-num-taps', '48']
    argv += GNB_OPTIONS
    env = os.environ.copy()
    env.pop('OAI_USRP_TX_THREAD_CPU', None)
    env['UHD_IMAGES_DIR'] = '/usr/share/uhd/images'
    env['RK_B01_BROADCAST_EVIDENCE'] = '1'
    env['LD_LIBRARY_PATH'] = str(BUILD)+':'+str(B01/'tools/local/usr/lib/aarch64-linux-gnu')+':/usr/local/cuda-13.0/lib64'
    env.update(GNB_ENV)
    path = ROOT/'logs'/('gnb-'+stage+'-'+stamp()+'.private.log')
    with path.open('xb') as out:
        placement = {'preexec_fn': lambda: os.sched_setaffinity(0, GNB_CPUSET)} if GNB_CPUSET else {}
        proc = subprocess.Popen(argv, cwd=BUILD, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True, **placement)
    ticks = Path(f'/proc/{proc.pid}/stat').read_text().split(') ', 1)[1].split()[19]
    save('logs/gnb-process.json', {'pid': proc.pid, 'start_ticks': ticks, 'stage': stage, 'log': str(path), 'argv': argv,
                                 'config_sha256': sha(CONFIG), 'binary_sha256': sha(BUILD/'nr-softmodem'), 'started_utc': stamp()})
    live_cir_seeded = False
    for _ in range(60):
        if not gnb_state():
            raise ValueError('RK gNB exited during startup; inspect '+str(path))
        text = path.read_text(errors='replace')
        if stage == 'live-cir' and not live_cir_seeded and 'CIR ZMQ initialized' in text:
            seeded = run([str(python_executable()), str(ROOT/'tools/cir_control.py'), 'unit', '--timeout-ms', '500'], timeout=5)
            if seeded.returncode == 0:
                live_cir_seeded = True
                save('results/live-cir-unit-seed.json', json.loads(seeded.stdout))
        if 'NGSetupResponse' in text and 'RF started cpu_meas_enabled' in text:
            if stage in ['ldpc', 'unit-cir', 'live-cir'] and 'Initialized CUDA LDPC decoder' not in text:
                time.sleep(1)
                continue
            if stage in ['unit-cir', 'live-cir'] and not all('B01_EVIDENCE CUDA_CIR direction='+d in text for d in ['rx', 'tx']):
                # The RK channel library intentionally bypasses its first 10s.
                # Require actual synchronized CUDA calls before modem RF1.
                time.sleep(1)
                continue
            if stage == 'live-cir' and not live_cir_seeded:
                time.sleep(1)
                continue
            verify_rf_log(text)
            print('RK gNB has NGSetupResponse and validated RF startup; PID', proc.pid, 'stage', stage)
            return
        time.sleep(1)
    raise ValueError('RK gNB NG Setup timeout; preserve startup evidence')


def verify_rf_log(text):
    required = ['ofdm_symbol_size 1536', 'fp->threequarter_fs=1', 'SIB1 freq: offsetToPointA 80',
                'Actual RX sample rate: 46.080000MSps', 'Actual TX sample rate: 46.080000MSps',
                'Actual RX frequency: 3.600000GHz', 'Actual TX frequency: 3.600000GHz',
                f'Actual RX gain: {RX_GAIN_DB:.6f}', 'Actual TX gain: 69.750000',
                'Actual RX bandwidth: 40.000000M', 'Actual TX bandwidth: 40.000000M',
                'Actual RX antenna: RX2', 'Actual TX antenna: TX/RX',
                'UHD version 4.6.0.0+ds1-5.1ubuntu0.24.04.1']
    missing = [x for x in required if x not in text]
    if missing:
        raise ValueError('B01 runtime RF readback missing: '+', '.join(missing))


def gnb_stop():
    record = gnb_state()
    if not record:
        print('No owned RK gNB process running.')
        return
    os.kill(record['pid'], signal.SIGINT)
    for _ in range(30):
        if not gnb_state():
            print('Owned RK gNB stopped.')
            return
        time.sleep(.5)
    raise ValueError('Owned RK gNB did not exit after SIGINT; inspect before further action')


def modem_audit():
    queries = ['ATI', 'AT+CGMM', 'AT+CGMR', 'AT+CFUN?', 'AT+QMBNCFG="List"', 'AT+QMBNCFG="AutoSel"',
               'AT+QMBNCFG="Select"', 'AT+QNWPREFCFG="mode_pref"', 'AT+QNWPREFCFG="nr5g_band"',
               'AT+QNWPREFCFG="nr5g_disable_mode"', 'AT+CGDCONT?', 'AT+QNWLOCK="common/5g"',
               'AT+QNWLOCK="common/4g"', 'AT+QNWLOCK="save_ctrl"', 'AT+QCFG="usbnet"', 'AT+QCFG="data_interface"']
    rows = []
    for command in queries:
        try:
            rows += at_commands([command])
        except ValueError as exc:
            rows.append({'command': command, 'error': str(exc)})
    save('results/modem-audit.redacted.json', json.loads(redact(json.dumps(rows))))
    print(redact(json.dumps(rows, indent=2)))


def registered(response):
    return bool(re.search(r'\+C5GREG:\s*\d,[15](?:\D|$)', response))


def register():
    if not gnb_state():
        raise ValueError('RK gNB must be running')
    rows = at_commands(['AT+CGMM', 'AT+CGMR', 'AT+QMBNCFG="List"', 'AT+QMBNCFG="AutoSel"', 'AT+QMBNCFG="Select"',
                        'AT+QNWPREFCFG="mode_pref"', 'AT+QNWPREFCFG="nr5g_band"', 'AT+QNWPREFCFG="nr5g_disable_mode"', 'AT+CGDCONT?'])
    responses = {x['command']: x['response'] for x in rows}
    if 'RM500Q-GL' not in responses['AT+CGMM'] or 'RM500QGLABR13A03M4G' not in responses['AT+CGMR']:
        raise ValueError('Unexpected modem identity/firmware')
    if not re.search(r'\+QMBNCFG: "List",\d+,1,1,"ROW_Commercial"', responses['AT+QMBNCFG="List"']) or '"AutoSel",0' not in responses['AT+QMBNCFG="AutoSel"']:
        raise ValueError('MBN differs from B01: preserve evidence, documented MBN recovery and physical power cycle required')
    expected = {'AT+QNWPREFCFG="mode_pref"': '"mode_pref",NR5G', 'AT+QNWPREFCFG="nr5g_band"': '"nr5g_band",78',
                'AT+QNWPREFCFG="nr5g_disable_mode"': '"nr5g_disable_mode",0'}
    if any(value not in responses[key] for key, value in expected.items()):
        raise ValueError('Network preferences differ; inspect before restoring B01 settings')
    contexts = re.findall(r'\+CGDCONT:\s*(\d+),"([^"]*)","([^"]*)"', responses['AT+CGDCONT?'])
    if contexts != [('1', 'IP', 'oai')]:
        raise ValueError('PDP definitions differ from B01; inspect custom contexts before modifying')
    at_commands(['AT+CFUN=1'])
    for _ in range(30):
        try:
            if '+CPIN: READY' in at_commands(['AT+CPIN?'])[0]['response']:
                break
        except ValueError:
            # CFUN1 may return before SIM initialization completes.
            pass
        time.sleep(1)
    else:
        raise ValueError('SIM initialization timeout')
    imsi = at_commands(['AT+CIMI'])[0]['response']
    if credentials()['IMSI'] not in imsi:
        raise ValueError('Actual SIM identity differs from the protected B01 credentials')
    for cmd in ['AT+QNWPREFCFG="policy_band"', 'AT+QNWPREFCFG="ue_capability_band"']:
        response = at_commands([cmd])[0]['response']
        band = re.search(r'\+QNWPREFCFG:\s*"nr5g_band",([^\r\n]+)', response)
        if not band or '78' not in band[1].strip().split(':'):
            raise ValueError('Effective SA policy/capability excludes n78; no blind lock retries')
    lock = '+QNWLOCK: "common/5g",0,639936,30,78'
    if lock not in at_commands(['AT+QNWLOCK="common/5g"'])[0]['response']:
        at_commands(['AT+QNWLOCK="common/5g",0,639936,30,78'], timeout=20)
    for _ in range(60):
        if registered(at_commands(['AT+C5GREG?'])[0]['response']):
            print('Real RM500Q-GL registered on the RK B01 profile.')
            return
        time.sleep(1)
    raise ValueError('Registration timeout; collect core/RK/modem evidence before changing a variable')


def data(action):
    print(checked(['/usr/bin/python3', str(ROOT/'tools/admin_qmi.py'), action], timeout=180).strip())


def ping(count):
    s = json.loads((ROOT/'secrets/qmi-session.json').read_text())
    source = s['address'].split('/')[0]
    routes = json.loads(checked(['ip', '-j', 'route', 'get', s['peer'], 'from', source]))
    route = routes[0]
    if route.get('dev') != s['interface'] or route.get('type') == 'local':
        raise ValueError('Test route bypasses the actual modem')
    from qmi_data import discover
    device, interface, sysdev = discover()
    if (device, interface, sysdev) != (s['device'], s['interface'], s['sys_device']):
        raise ValueError('USB/QMI interface identity changed')
    driver = (Path('/sys/class/net')/interface/'device/driver').resolve().name
    if driver != 'qmi_wwan':
        raise ValueError('Unexpected modem data driver: '+driver)
    result = run(['ping', '-I', interface, '-c', str(count), '-W', '3', s['peer']], timeout=count*5+15)
    match = re.search(r'(\d+) packets transmitted, (\d+) received', result.stdout)
    passed = result.returncode == 0 and match and int(match[1]) == count and int(match[2]) == count
    record = {'utc': stamp(), 'route': route, 'interface': interface, 'source': source, 'usb_parent': sysdev, 'driver': driver,
              'stdout': result.stdout, 'stderr': result.stderr, 'returncode': result.returncode, 'passed': bool(passed)}
    save('results/ping-'+stamp()+'.json', record)
    print(result.stdout, end='')
    if not passed:
        raise ValueError('Radio-bound ping failed')
    return record


def collect():
    record = gnb_state()
    if record:
        text = Path(record['log']).read_text(errors='replace')
        verify_rf_log(text)
        (ROOT/'results/gnb-latest.redacted.log').write_text(redact(text))
        try:
            maps = Path(f'/proc/{record["pid"]}/maps').read_text()
            maps_access = 'direct'
        except PermissionError:
            # A capability-bearing executable is not ptrace-readable by its owner.
            maps = checked(['docker', 'run', '--rm', '--network', 'none', '--read-only', '--pid', 'host',
                            '--cap-drop', 'ALL', '--cap-add', 'SYS_PTRACE', '--cap-add', 'DAC_READ_SEARCH',
                            '--security-opt', 'apparmor=unconfined',
                            '--entrypoint', '/bin/cat',
                            'oaisoftwarealliance/trf-gen-cn5g:latest@sha256:3f9ab2e401d2a010b568e78db087b5d1526b8756f1056087939116f6138340a6',
                            f'/proc/{record["pid"]}/maps'])
            maps_access = 'read-only process-map helper'
        save('results/runtime.json', dict(record, loaded_libraries=sorted(set(re.findall(r'/[^\s]+\.so[^\s]*', maps))),
                                          maps_access=maps_access, collected_utc=stamp()))
        if 'libuhd.so.4.6.0' not in maps or 'libuhd.so.4.8' in maps:
            raise ValueError('Actual process UHD mapping differs from stock B01 4.6')
        if record['stage'] in ['ldpc', 'unit-cir', 'live-cir']:
            if str(BUILD/'libldpc_cuda.so') not in maps or 'B01_EVIDENCE CUDA_LDPC completed' not in text:
                raise ValueError('Actual CUDA LDPC call/library evidence missing')
            if '/cuda-13.0/' not in maps or '/cuda-13.5/' in maps:
                raise ValueError('Actual CUDA runtime is not the isolated pinned 13.0 library')
        if record['stage'] in ['unit-cir', 'live-cir']:
            source_lib = 'libcir_file.so' if record['stage'] == 'unit-cir' else 'libcir_zmq.so'
            for libname in ['libchn_emu.so', source_lib]:
                if str(BUILD/libname) not in maps:
                    raise ValueError('Unit CIR library not actually loaded: '+libname)
            if not all('B01_EVIDENCE CUDA_CIR direction='+d in text for d in ['rx', 'tx']):
                raise ValueError('Actual RX/TX CUDA CIR calls missing')
    logs = checked(CORE+['logs', '--no-color', '--timestamps', '--tail', '1500', 'oai-amf', 'oai-ausf', 'oai-smf', 'oai-upf'])
    (ROOT/'results/core-latest.redacted.log').write_text(redact(logs))
    routes = json.loads(checked(['docker', 'exec', 'oai-b210-rm500q-oai-ext-dn-1', 'ip', '-j', 'route', 'show', '12.79.0.0/24']))
    if not any(r.get('gateway') == '192.168.79.134' for r in routes):
        raise ValueError('ext-DN return route does not use the B01 UPF')
    upf = json.loads(checked(['docker', 'exec', 'oai-b210-rm500q-oai-upf-1', 'ip', '-j', 'address', 'show', 'tun0']))
    scheduler = checked(['ps', '-L', '-p', str(record['pid']), '-o', 'tid,comm,cls,rtprio,psr']) if record else ''
    save('results/network-runtime.json', {'ext_dn_return_route': routes, 'upf_tun0': upf,
                                         'gnb_scheduler': scheduler,
                                         'mps_server_pids': run(['ps', '-C', 'nvidia-cuda-mps-server', '-o', 'pid=']).stdout.strip()})
    if record:
        stage_dir = ROOT/'results'/record['stage']
        stage_dir.mkdir(exist_ok=True, mode=0o700)
        for name in ['runtime.json', 'network-runtime.json', 'gnb-latest.redacted.log', 'core-latest.redacted.log']:
            (stage_dir/name).write_bytes((ROOT/'results'/name).read_bytes())
        for tag, filename in [('BCCH-BCH-Message', 'generated-MIB.xer'), ('BCCH-DL-SCH-Message', 'generated-SIB1.xer')]:
            xml = re.search('<'+tag+'>.*?</'+tag+'>', text, re.S)
            if not xml:
                raise ValueError('Generated broadcast evidence missing: '+tag)
            (stage_dir/filename).write_text(xml[0]+'\n')
    print('Collected RK runtime and redacted core evidence.')


def reregister():
    initial = gnb_state()
    if not initial:
        raise ValueError('No running RK gNB')
    result = {'started_utc': stamp(), 'gnb': initial, 'config_sha256': sha(CONFIG), 'target': 10, 'cycles': [], 'complete': False}
    initial_lock_sha = sha(ROOT/'software.lock.json')
    try:
        for i in range(1, 11):
            verify_files()
            current = gnb_state()
            if (current != initial or sha(CONFIG) != CONFIG_SHA or sha(ROOT/'software.lock.json') != initial_lock_sha
                    or sha(BUILD/'nr-softmodem') != initial['binary_sha256']):
                raise ValueError('gNB identity/configuration changed during acceptance')
            data('disconnect')
            start = datetime.datetime.now(datetime.timezone.utc).isoformat()
            cycle = {'cycle': i, 'start_utc': start, 'passed': False,
                     'gnb_pid': current['pid'], 'binary_sha256': sha(BUILD/'nr-softmodem'),
                     'config_sha256': sha(CONFIG), 'software_lock_sha256': sha(ROOT/'software.lock.json')}
            result['cycles'].append(cycle)
            at_commands(['AT+CFUN=0'])
            if registered(at_commands(['AT+C5GREG?'])[0]['response']):
                raise ValueError('CFUN0 did not remove old registration')
            at_commands(['AT+CFUN=1'])
            t0 = time.monotonic()
            for _ in range(60):
                if registered(at_commands(['AT+C5GREG?'])[0]['response']):
                    break
                time.sleep(1)
            else:
                raise ValueError('Cycle registration timeout')
            cycle['registration_seconds'] = round(time.monotonic()-t0, 3)
            cycle['queries'] = at_commands(['AT+QENG="servingcell"', 'AT+QNWLOCK="common/5g"'])
            if '+QNWLOCK: "common/5g",0,639936,30,78' not in cycle['queries'][1]['response']:
                raise ValueError('Full PCI0 lock changed')
            logs = checked(CORE+['logs', '--no-color', '--timestamps', '--since', start, 'oai-amf', 'oai-ausf'])
            corelog = 'results/cycle-'+str(i).zfill(2)+'.core.redacted.log'
            (ROOT/corelog).write_text(redact(logs))
            cycle['core_log'] = corelog
            cycle['fresh_amf_registered'] = 'has been registered to the network' in logs
            cycle['fresh_ausf_authenticated'] = 'Authentication successful by home network' in logs
            if not cycle['fresh_amf_registered'] or not cycle['fresh_ausf_authenticated']:
                raise ValueError('Fresh core authentication/registration evidence missing')
            data('connect')
            cycle['ping'] = ping(3)
            cycle['passed'] = True
            save('results/ten-reregistrations.redacted.json', json.loads(redact(json.dumps(result))))
            print('Cycle', i, 'PASS; registration seconds', cycle['registration_seconds'], flush=True)
        result['complete'] = True
        result['finished_utc'] = stamp()
    finally:
        save('results/ten-reregistrations.redacted.json', json.loads(redact(json.dumps(result))))
    print('10/10 complete; last QMI data session retained online.')


def status():
    rows = core_records()
    result = {'utc': stamp(), 'gnb': gnb_state(), 'core': {d['Config']['Labels']['com.docker.compose.service']: (d['State'].get('Health', {}).get('Status', d['State']['Status']) if d['State']['Running'] else d['State']['Status']) for d in rows},
              'qmi_session_recorded': (ROOT/'secrets/qmi-session.json').exists()}
    result['modem'] = at_commands(['AT+CFUN?', 'AT+C5GREG?', 'AT+QNWLOCK="common/5g"'])
    print(redact(json.dumps(result, indent=2)))


def verify():
    verify_files()
    if not gnb_state():
        print('Offline files verified; RK gNB is stopped, so live acceptance was not checked.')
        return
    if not core_ready() or not registered(at_commands(['AT+C5GREG?'])[0]['response']):
        raise ValueError('Live core/modem registration verification failed')
    collect()
    ping(3)
    print('Live RK identity, RF readbacks, actual plugin/library paths, registration and radio data verified.')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['start', 'verify', 'core-start', 'gnb-start', 'gnb-stop', 'radio-off', 'modem-audit', 'register', 'connect', 'disconnect', 'ping', 'collect', 're-registration', 'status', 'stop'])
    parser.add_argument('--stage', choices=['minimal', 'ldpc', 'unit-cir', 'live-cir'], default='minimal')
    parser.add_argument('--count', type=int, default=20)
    parser.add_argument('--rx-gain-db',type=int,choices=[40,45,58],help='Actual RX gain; --stats working baseline defaults to45dB')
    parser.add_argument('--pusch-snr-db',type=int,choices=[15,20,25],help='PUSCH closed-loop target; --stats working baseline defaults to25dB')
    args = parser.parse_args()
    with (ROOT/'logs/lifecycle.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        actions = {'verify': verify,
                   'core-start': core_start, 'gnb-start': lambda: gnb_start(args.stage), 'gnb-stop': gnb_stop,
                   'radio-off': lambda: at_commands(['AT+CFUN=0']),
                   'modem-audit': modem_audit, 'register': register, 'connect': lambda: data('connect'),
                   'disconnect': lambda: data('disconnect'), 'ping': lambda: ping(args.count), 'collect': collect,
                   're-registration': reregister, 'status': status}
        if args.action == 'start':
            core_start()
            current = gnb_state()
            if current and current['stage'] != args.stage:
                raise ValueError('Running RK stage differs; stop explicitly before switching')
            if not current:
                gnb_start(args.stage)
            register()
            if not (ROOT/'secrets/qmi-session.json').exists():
                data('connect')
            ping(args.count)
            collect()
        elif args.action == 'stop':
            data('disconnect')
            at_commands(['AT+CFUN=0'])
            gnb_stop()
            checked(['docker', 'stop', *[d['Id'] for d in core_records()]], timeout=120)
            print('Owned QMI, target modem, owned RK gNB and nine reused core services stopped; volumes preserved.')
        else:
            actions[args.action]()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = redact(str(exc))
        failure = {'utc': stamp(), 'error': error}
        save('results/failure-'+stamp()+'.json', failure)
        save('results/failure-latest.json', failure)
        print(error, file=sys.stderr)
        sys.exit(1)
