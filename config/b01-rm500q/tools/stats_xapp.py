#!/usr/bin/env python3
"""Read-only FlexRIC MAC subscription -> GUI UE_stats on localhost:5558."""
import json
from pathlib import Path
import signal
import sys
import threading
import time

import zmq

from stats_metrics import Measurements

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'build/flexric-e2/examples/xApp/python3'))
import xapp_sdk as ric


def main():
    running = threading.Event(); running.set()
    lock = threading.Lock()
    measured = Measurements()
    callback_errors = []

    class Callback(ric.mac_cb):
        def handle(self, indication):
            try:
                rows = []
                for ue in indication.ue_stats:
                    rows.append({'rnti': int(ue.rnti), 'dl_bytes': int(ue.dl_aggr_bytes_sdus), 'ul_bytes': int(ue.ul_aggr_bytes_sdus),
                                 'mcs_down': int(ue.dl_mcs1), 'mcs_up': int(ue.ul_mcs1),
                                 'bler_down': float(ue.dl_bler), 'bler_up': float(ue.ul_bler),
                                 'pusch_snr_up': float(ue.pusch_snr), 'pucch_snr_up': float(ue.pucch_snr),
                                 'num_prbs_down': int(ue.dl_sched_rb), 'num_prbs_up': int(ue.ul_sched_rb)})
                with lock:
                    measured.update(int(indication.tstamp), rows)
            except Exception as exc:
                callback_errors.append(type(exc).__name__+': '+str(exc))

    for sig in [signal.SIGINT, signal.SIGTERM]:
        signal.signal(sig, lambda *_: running.clear())
    context = zmq.Context()
    pub = context.socket(zmq.PUB)
    pub.setsockopt(zmq.LINGER, 0)
    pub.bind('tcp://127.0.0.1:5558')
    callback, handles = Callback(), []
    ric.init_with_config(str(ROOT/'flexric.conf'), str(ROOT/'build/e2-install/lib/flexric')+'/')
    try:
        for _ in range(100):
            nodes = ric.conn_e2_nodes()
            if nodes:
                break
            if not running.is_set():
                return
            time.sleep(.2)
        else:
            raise ValueError('No real E2 gNB connected')
        if len(nodes) != 1:
            raise ValueError('Expected exactly one B01 E2 node')
        node = nodes[0]
        if int(node.id.plmn.mcc) != 1 or int(node.id.plmn.mnc) != 1 or int(node.id.nb_id.nb_id) != 3584:
            raise ValueError('Connected E2 node does not match B01 gNB identity')
        handles.append(ric.report_mac_sm(node.id, ric.Interval_ms_10, callback))
        print('B01_STATS subscribed real MAC E2 node, interval10ms, ZMQ127.0.0.1:5558', flush=True)
        count = 0
        journal = ROOT/'logs'/('stats-measurements-'+time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())+'.private.jsonl')
        with journal.open('a') as stream:
            while running.is_set():
                if callback_errors:
                    raise ValueError(callback_errors[0])
                with lock:
                    payload = measured.payload()
                pub.send_multipart([b'ue_stats', json.dumps(payload, allow_nan=False).encode()])
                stream.write(json.dumps(payload, allow_nan=False)+'\n');stream.flush()
                count += 1
                if count % 10 == 0:
                    print('B01_STATS', payload['stats_status'], payload['UE_stats'], flush=True)
                time.sleep(.1)
    finally:
        # Release the public endpoint before native SDK cleanup, which can wait
        # indefinitely for an E2 unsubscribe response during peer shutdown.
        pub.close();context.term()
        for handle in handles:
            ric.rm_report_mac_sm(handle)
        deadline = time.monotonic()+5
        while not ric.try_stop() and time.monotonic() < deadline:
            time.sleep(.1)


if __name__ == '__main__':
    main()
