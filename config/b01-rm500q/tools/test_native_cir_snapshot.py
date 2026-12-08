#!/usr/bin/env python3
"""Offline native regression: reject partial updates and isolate RX/TX snapshots."""
import ctypes as C
import json
from pathlib import Path
import struct
import subprocess
import threading

import zmq

ROOT=Path(__file__).resolve().parents[1]


def main():
    if subprocess.run(['ps','-C','nr-softmodem','-o','pid='],capture_output=True,text=True).stdout.strip():
        raise ValueError('Native offline test requires all gNBs stopped')
    library=C.CDLL(str(ROOT/'build/ran-rt/libcir_zmq.so'))
    library.cir_zmq_init.argtypes=[C.c_int,C.c_int,C.c_int,C.c_float,C.c_float]
    library.cir_zmq_read.restype=C.c_void_p
    assert library.cir_zmq_init(48,14,1536,30000,3600000000)==0
    context=zmq.Context();client=context.socket(zmq.REQ)
    client.setsockopt(zmq.RCVTIMEO,3000);client.setsockopt(zmq.LINGER,0)
    client.connect('tcp://127.0.0.1:5555')
    def send(norm,bad=False):
        message={'msg_type':'cir','sigma_scaling':1,'sigma_max':0,'norms':[norm]*14,
                 'taps':([1,0]+[0]*94)*14,'tap_indices':list(range(48))*14}
        if bad:message['taps'][-1]='invalid'
        client.send_json(message);return client.recv_json()
    try:
        assert send(2)['msg_type']=='cir_ack'
        ready,changed=threading.Event(),threading.Event();out={}
        def reader():
            try:
                pointer=library.cir_zmq_read();initial=C.string_at(pointer,484*14)
                ready.set();assert changed.wait(5)
                out['stable_until_same_reader_refreshes']=C.string_at(pointer,484*14)==initial
                refreshed=C.string_at(library.cir_zmq_read(),484*14)
                out['new_complete_snapshot']=all(struct.unpack_from('f',refreshed,484*i)[0]==3 for i in range(14))
            except Exception as error:out['error']=str(error);ready.set()
        worker=threading.Thread(target=reader);worker.start();assert ready.wait(3)
        assert send(3)['msg_type']=='cir_ack'
        before=C.string_at(library.cir_zmq_read(),484*14)
        changed.set();worker.join(timeout=5);assert not worker.is_alive()
        assert out.get('stable_until_same_reader_refreshes') and out.get('new_complete_snapshot'),out
        assert send(9,bad=True)['msg_type']=='error'
        assert C.string_at(library.cir_zmq_read(),484*14)==before
        result=dict(out,passed=True,rejected_update_preserves_entire_previous_CIR=True,RF_started=False)
        (ROOT/'results/native-cir-snapshot.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2))
    finally:client.close();context.term()


if __name__=='__main__':main()
