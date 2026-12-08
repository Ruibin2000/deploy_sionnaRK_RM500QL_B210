#!/usr/bin/env python3
"""Verify real GUI subscription and UL/DL radio traffic; no fake measurements."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import pandas as pd
import gui_stats

from sionna_rt_gui.config import load_config
from sionna_rt_gui.srk_demo import SrkDemo
from sionna_rt_gui.srk_stats_client import UEStatsSubscriber, ReceiveResult, STATS_FIELDS_NAMES

ROOT=Path(__file__).resolve().parents[1]


def checked(argv):
    return subprocess.check_output(argv,text=True,stderr=subprocess.STDOUT,timeout=15)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds',type=int,default=8)
    args=parser.parse_args()
    s=json.loads((ROOT/'secrets/qmi-session.json').read_text())
    source=s['address'].split('/')[0]
    route=json.loads(checked(['ip','-j','route','get',s['peer'],'from',source]))[0]
    assert route.get('dev')==s['interface'] and route.get('type')!='local'
    cfg=load_config(str(ROOT/'gui.yaml'))
    assert cfg.srk_demo.stats_plotting_mode_i==3
    gui_stats.configure()
    widget=object.__new__(SrkDemo)
    widget.cfg=cfg.srk_demo
    widget.main=SimpleNamespace(animation_config=SimpleNamespace(playing=False))
    widget.stats_history=defaultdict(lambda:pd.DataFrame(columns=['ue_id','is_fake']+list(STATS_FIELDS_NAMES)))
    widget.stats_baselines_reference_timestamp=None
    subscriber=UEStatsSubscriber()
    subscriber.connect('127.0.0.1',5558,topic='ue_stats')
    reports=[]
    def consume():
        for _ in range(50):
            status,payload=subscriber.try_receive()
            if status!=ReceiveResult.SUCCESS:break
            assert not payload.get('is_fake',False)
            if payload.get('stats_status')=='live':
                reports.append(payload)
                widget.process_ue_stats(payload)
    result={'gnb':json.loads((ROOT/'logs/gnb-process.json').read_text()),'route':route,
            'interface':s['interface'],'source':source,'peer':s['peer'],'flows':[]}
    try:
        end=time.monotonic()+1
        while time.monotonic()<end:consume();time.sleep(.02)
        for direction in ['uplink','downlink']:
            port='5203'
            checked(['docker','exec','-d','oai-b210-rm500q-oai-ext-dn-1','iperf3','-s','-1','-p',port])
            time.sleep(.3)
            command=['iperf3','-c',s['peer'],'-p',port,'-B',source,'-t',str(args.seconds),'-J']
            if direction=='downlink':command+=['-R']
            before=len(reports)
            proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            deadline=time.monotonic()+args.seconds+20
            while proc.poll() is None and time.monotonic()<deadline:
                consume();time.sleep(.02)
            if proc.poll() is None:
                proc.terminate();proc.wait(timeout=5)
                raise ValueError('Owned iperf client timed out')
            out,err=proc.communicate(timeout=5)
            if proc.returncode:raise ValueError('Radio iperf failed: '+err+out)
            flow=json.loads(out)
            if 'error' in flow:raise ValueError(flow['error'])
            consume()
            key='goodput_up' if direction=='uplink' else 'goodput_down'
            rows=[ue for report in reports[before:] for ue in report['UE_stats']]
            positive=[x[key] for x in rows if x.get('rate_valid') and x.get(key,0)>0]
            assert positive,'No positive measured DRB rate for '+direction
            assert all(0<=x['mcs_down']<=28 and 0<=x['mcs_up']<=28 for x in rows)
            result['flows'].append({'direction':direction,'iperf':flow,'samples':len(rows),
                'positive_rate_samples':len(positive),'maximum_measured_drb_mbps':max(positive),
                'mcs_down_observed':sorted(set(x['mcs_down'] for x in rows)),
                'mcs_up_observed':sorted(set(x['mcs_up'] for x in rows))})
            print(direction,'real samples',len(rows),'max DRB Mbps',round(max(positive),3),flush=True)
        assert widget.stats_history and any(not df['goodput_down'].isna().all() and not df['goodput_up'].isna().all() for df in widget.stats_history.values())
        result.update(passed=True,actual_gui_subscriber=True,actual_gui_history_consumer=True,
                      gui_window_opened=False,records=len(reports),is_fake=False,
                      rate_source='Actual MAC LCID>=4 RLC-PDU byte deltas, not application goodput or MAC TBS')
        (ROOT/'results/e2-live-stats-validation.json').write_text(json.dumps(result,indent=2)+'\n')
        with (ROOT/'results/e2-live-gui-samples.jsonl').open('w') as stream:
            for report in reports:stream.write(json.dumps(report)+'\n')
        print('Real xApp -> ZMQ -> installed GUI subscriber/history PASS.',flush=True)
    finally:
        subscriber.disconnect()


if __name__=='__main__':main()
