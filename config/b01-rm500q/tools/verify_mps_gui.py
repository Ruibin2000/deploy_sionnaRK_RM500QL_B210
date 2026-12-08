#!/usr/bin/env python3
"""Real desktop GUI/CIR + radio ping, MPS membership and UHD deadline check."""
import collections
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import time

import mps_runtime
import realtime_profile
from baseline import ROOT, save, stamp
from cir_control import exchange


def markers(text):
    runs=re.findall(r'(?:^|[\n\r])([ULOD]+)(?=[\[\d\n\r\x1b]|$)',text)
    return dict(collections.Counter(''.join(runs)))


def noise_parameters_match(events, with_noise):
    messages=[row['message'] for row in events
              if row.get('event')=='request' and row.get('message',{}).get('msg_type')=='cir']
    if not messages:
        return False
    if with_noise:
        return all(row.get('sigma_scaling',0)>0 and row.get('sigma_max',0)>0 for row in messages)
    return all(row.get('sigma_scaling')==0 and row.get('sigma_max')==0 for row in messages)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-noise',action='store_true',help='Validate forwarded nonzero GUI noise parameters')
    args=parser.parse_args()
    record=json.loads((ROOT/'logs/gnb-process.json').read_text())
    assert realtime_profile.is_tuned_configuration(record['argv'])
    mps_runtime.require_client(record['pid'])
    log=Path(record['log']);offset=log.stat().st_size
    qmi=json.loads((ROOT/'secrets/qmi-session.json').read_text());source=qmi['address'].split('/')[0]
    route=json.loads(subprocess.check_output(['ip','-j','route','get',qmi['peer'],'from',source],text=True))[0]
    assert route['dev']==qmi['interface']
    result={'started_utc':stamp(),'gnb_pid':record['pid'],'gnb_config_sha256':record['config_sha256'],
            'gnb_binary_sha256':record['binary_sha256'],'route':route,'source':source,
            'GUI_automatic_CIR_start_after_s':10,'gui_seconds':45,'radio_restarted':False,
            'GUI_noise_enabled':args.with_noise}
    capture=ROOT/'logs'/('gui-validation-'+stamp()+'.log')
    command=[str(ROOT/'gui'),'--validate-seconds','45','--validate-send-cir']
    if args.with_noise:command.append('--with-noise')
    with capture.open('xb') as stream:
        gui=subprocess.Popen(command,
                             stdout=stream,stderr=subprocess.STDOUT,env=os.environ.copy(),start_new_session=True)
    try:
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            if gui.poll() is not None:raise ValueError('GUI exited before readiness: '+capture.read_text())
            state=ROOT/'logs/gui-process.json'
            proof=ROOT/'results/gui-mps-membership.json'
            if state.exists() and proof.exists():
                owned=json.loads(state.read_text());info=json.loads(proof.read_text())
                if owned['launcher']['pid']==gui.pid and owned.get('window',{}).get('pid')==info['pid']:
                    result['gui']=info;break
            time.sleep(.2)
        else:raise ValueError('Actual GUI initialization timeout: '+capture.read_text())
        result['both_client_membership']=mps_runtime.require_client(info['pid'])
        assert record['pid'] in [p for v in result['both_client_membership'].values() for p in v]
        ping=subprocess.run(['ping','-n','-I',source,'-c','70','-i','0.5','-W','1',qmi['peer']],
                            capture_output=True,text=True,timeout=50)
        result['ping']={'stdout':ping.stdout,'stderr':ping.stderr,'returncode':ping.returncode}
        result['gui_exit_code']=gui.wait(timeout=30)
        delta=log.read_bytes()[offset:].decode(errors='replace')
        result['UHD_markers_during_GUI']=markers(delta)
        result['rx_overflows_during_GUI']=delta.count('ERROR_CODE_OVERFLOW')
        result['UL_failure_releases_during_GUI']=delta.count('UL failure timer expiry')
        with gzip.open(Path(owned['capture'])/'messages.jsonl.gz','rt') as stream:
            events=[json.loads(line) for line in stream]
        result['CIR_requests']=sum(x.get('event')=='request' and x.get('message',{}).get('msg_type')=='cir' for x in events)
        result['CIR_acks']=sum(x.get('cir_acknowledged',False) for x in events)
        result['CIR_timeouts']=sum(x.get('upstream_timed_out',False) for x in events)
        result['forwarded_noise_parameters_match_mode']=noise_parameters_match(events,args.with_noise)
        result['passed']=(ping.returncode==0 and '70 received' in ping.stdout and result['gui_exit_code']==0
                          and result['CIR_requests']>0 and result['CIR_acks']==result['CIR_requests']
                          and not result['CIR_timeouts'] and not result['UHD_markers_during_GUI']
                          and not result['rx_overflows_during_GUI'] and not result['UL_failure_releases_during_GUI']
                          and result['forwarded_noise_parameters_match_mode'])
    except Exception as error:
        result.update(passed=False,error=str(error))
    finally:
        if gui.poll() is None:
            mps_runtime.stop_gui()
            gui.wait(timeout=20)
        result['restored_unit_CIR']=exchange('unit','tcp://127.0.0.1:5555',2000)
        result['completed_utc']=stamp()
        save('results/mps-gui-validation.json',result)
        save('results/mps-gui-validation-'+result['started_utc']+'.json',result)
    print(json.dumps(result,indent=2),flush=True)
    if not result['passed']:raise SystemExit(1)


if __name__=='__main__':main()
