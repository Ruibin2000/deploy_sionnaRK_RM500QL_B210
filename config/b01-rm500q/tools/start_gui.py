#!/usr/bin/env python3
"""Launch only the B01 CIR relay and desktop GUI; never starts services or RF."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import time
import mps_runtime
import realtime_profile
from baseline import save

from cir_control import exchange

ROOT = Path(__file__).resolve().parents[1]
RK = ROOT.parents[1]


def stop_child(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--with-noise',action='store_true',help='Forward GUI noise settings to the native channel emulator')
    parser.add_argument('--send-cir',action='store_true',help='Start animation and automatic CIR updates after GUI readiness')
    parser.add_argument('--validate-seconds',type=int,default=0,help=argparse.SUPPRESS)
    parser.add_argument('--validate-send-cir',action='store_true',help=argparse.SUPPRESS)
    args = parser.parse_args()
    gui = ['taskset','-c',','.join(map(str,realtime_profile.GUI_CPUS)),sys.executable,str(ROOT/'tools/gui_app.py')]
    if args.with_noise:gui += ['--with-noise']
    if args.send_cir:gui += ['--send-cir']
    if args.validate_seconds:
        gui += ['--validate-seconds',str(args.validate_seconds)]
    if args.validate_send_cir:
        gui += ['--validate-send-cir']
    if args.dry_run:
        print('Native CIR endpoint: tcp://127.0.0.1:5555; GUI relay: tcp://127.0.0.1:5556')
        print('Shared private MPS: gNB80%, GUI20%; GUI CPUs10-12 SCHED_OTHER.')
        print('Added noise: '+('GUI parameters forwarded unchanged' if args.with_noise else 'fixed to zero'))
        print(shlex.join(gui))
        return
    if not os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'):
        raise ValueError('Run this command in a terminal in the local graphical desktop session.')
    exchange('config', 'tcp://127.0.0.1:5555', 2000)
    realtime_profile.topology()
    gnb=json.loads((ROOT/'logs/gnb-process.json').read_text())
    if not realtime_profile.is_tuned_configuration(gnb['argv']):
        raise ValueError('GUI needs the tuned MPS profile: stop then run start --stats --stage live-cir')
    mps_runtime.require_client(gnb['pid'])
    os.umask(0o077)
    capture = ROOT/'logs'/('gui-cir-'+time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
    capture.mkdir(mode=0o700)
    relay_command = [sys.executable, str(ROOT/'tools/cir_relay.py'), '--listen', 'tcp://127.0.0.1:5556',
                     '--upstream', 'tcp://127.0.0.1:5555', '--capture-dir', str(capture)]
    if not args.with_noise:relay_command += ['--zero-added-noise']
    relay = window = None
    previous = {}
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    with (ROOT/'logs/gui.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            for sig in [signal.SIGINT, signal.SIGTERM]:
                previous[sig] = signal.signal(sig, interrupted)
            relay = subprocess.Popen(relay_command, cwd=RK, start_new_session=True)
            for _ in range(50):
                if relay.poll() is not None:
                    raise ValueError('CIR relay exited before readiness; check that port5556 is free')
                if (capture/'relay-ready.json').exists():
                    break
                time.sleep(.1)
            else:
                raise ValueError('CIR relay readiness timeout')
            env = mps_runtime.environment('gui')
            console=capture/'gui-console.log'
            preferences=ROOT/'logs/gui-settings'
            preferences.mkdir(mode=0o700,exist_ok=True)
            with console.open('xb') as stream:
                window = subprocess.Popen(gui, cwd=preferences, env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            time.sleep(.1)
            save('logs/gui-process.json',{'launcher':mps_runtime.process(os.getpid()),'window':mps_runtime.process(window.pid),
                                         'relay':mps_runtime.process(relay.pid),'capture':str(capture),'console':str(console),
                                         'GUI_noise_enabled':args.with_noise,'automatic_CIR_requested':args.send_cir})
            print('GUI CIR journal:', capture, flush=True)
            print('GUI console:',console,flush=True)
            print('Added noise: '+('GUI parameters forwarded unchanged' if args.with_noise else 'fixed to zero'),flush=True)
            print('Close the GUI or Ctrl+C to stop only this GUI/relay. The last CIR stays active until explicitly restored.', flush=True)
            while window.poll() is None:
                if relay.poll() is not None:
                    raise ValueError('CIR relay exited; closing this GUI session')
                time.sleep(.2)
            if window.returncode:
                print(console.read_text(errors='replace')[-6000:],file=sys.stderr)
            return window.returncode
        finally:
            stop_child(window)
            stop_child(relay)
            for sig, handler in previous.items():
                signal.signal(sig, handler)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
