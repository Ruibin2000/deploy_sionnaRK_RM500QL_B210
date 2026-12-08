#!/usr/bin/env python3
"""Offline actual RK ZMQ/GUI client/CUDA test; no gNB, USB, modem or window."""
import array
import ctypes as C
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time

import numpy as np

from cir_control import check_config, exchange
from cir_relay import serve
from sionna_rt_gui.config import load_config
from sionna_rt_gui.srk_channel_client import ChannelEmulatorClient
from sionna_rt_gui.srk_client_base import ReceiveResult

ROOT = Path(__file__).resolve().parents[1]


class RecordingClient(ChannelEmulatorClient):
    def __init__(self, *args):
        self.responses = []
        super().__init__(*args)

    def try_receive(self):
        status, result = super().try_receive()
        if status == ReceiveResult.SUCCESS:
            self.responses.append(result)
        return status, result


def main():
    if subprocess.run(['ps', '-C', 'nr-softmodem', '-o', 'pid='], capture_output=True, text=True).stdout.strip():
        raise ValueError('Offline test requires all gNBs stopped')
    for port in [5555, 5556]:
        with socket.socket() as check:
            check.bind(('0.0.0.0', port))
    native = C.CDLL(os.environ.get('B01_TEST_ZMQ_LIBRARY',str(ROOT/'build/ran/libcir_zmq.so')))
    native.cir_zmq_init.argtypes = [C.c_int, C.c_int, C.c_int, C.c_float, C.c_float]
    native.cir_zmq_read.restype = C.c_void_p
    native.cir_zmq_get_sigma_scaling.restype = C.c_float
    native.cir_zmq_get_sigma_max.restype = C.c_float
    assert native.cir_zmq_init(48, 14, 1536, 30000, 3600000000) == 0
    seed = exchange('unit', 'tcp://127.0.0.1:5555', 2000)
    check_config(seed['configuration'])
    assert native.cir_zmq_get_sigma_max() == 0
    assert native.cir_zmq_get_sigma_scaling() == 1
    packed = C.create_string_buffer(C.string_at(native.cir_zmq_read(), 484*14))
    # Actual 48-tap packing on actual B01 circular buffers, without any SDR.
    gpu = C.CDLL(os.environ.get('B01_TEST_CHANNEL_LIBRARY',str(ROOT/'build/ran/libchn_emu.so')))
    gpu.chn_emu_cuda_init.argtypes = [C.c_int, C.c_int, C.c_float, C.c_float]
    gpu.chn_emu_cuda_compute.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_int, C.c_char_p, C.c_void_p]
    assert gpu.b01_chn_emu_cuda_runtime_version() == 13000
    assert gpu.chn_emu_cuda_init(48, 14, 1, 0) == 0
    time.sleep(10.2)
    frame, slot = 460800, 23040
    data = array.array('h', ((i*37 % 6001)-3000 for i in range(frame*2)))
    before = data.tobytes()
    buf = (C.c_int16*len(data)).from_buffer(data)
    gpu.chn_emu_cuda_compute(buf, slot, frame, 1668, 1644, frame-12000, b'rx', packed)
    assert data.tobytes() == before
    stop, ready = threading.Event(), threading.Event()
    capture = ROOT/'logs'/('gui-offline-'+time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
    thread = threading.Thread(target=serve, args=('tcp://127.0.0.1:5556', 'tcp://127.0.0.1:5555', capture),
                              kwargs={'zero_added_noise': True, 'stop': stop, 'ready': lambda _: ready.set()}, daemon=True)
    thread.start()
    client = None
    try:
        assert ready.wait(3)
        cfg = load_config(str(ROOT/'gui.yaml'))
        assert cfg.paths.bandwidth == 46080000 and cfg.paths.num_time_steps == 14
        client = RecordingClient(cfg.srk_demo, cfg.paths)
        received = []
        # The installed method is annotated bool but returns None on success;
        # validate the real received callback/config instead of its return.
        client.connect_and_receive_config_blocking('127.0.0.1', 5556, retries=1, config_wait_s=3, process_config=received.append)
        assert received, 'No configuration received by the actual GUI client'
        check_config(received[0])
        taps = np.zeros((1, 1, 1, 1, 14, 101), dtype=np.complex64)
        taps[..., 0] = .75+.25j
        assert client.maybe_send_cir(taps, time.time(), skip_throttle=True)
        for _ in range(100):
            client.tick()
            if any(x.get('msg_type') == 'cir_ack' for x in client.responses):
                break
            time.sleep(.05)
        else:
            raise ValueError('Actual GUI client CIR was not acknowledged')
        assert native.cir_zmq_get_sigma_max() == 0
        assert native.cir_zmq_get_sigma_scaling() == 1
        result = {'passed': True, 'actual_native_zmq_library': True, 'actual_installed_gui_client': True,
                  'gui_config_response': received[0], 'gui_cir_ack': True, 'zero_added_noise_verified': True,
                  'cuda48tap_b01_buffer_exact': True, 'slot_samples': slot, 'frame_samples': frame,
                  'cuda_runtime_api': 13000, 'rf_started': False, 'core_started': False,
                  'gui_window_started': False, 'live_gui_radio_acceptance': 'Not part of this offline check',
                  'channel_library':os.environ.get('B01_TEST_CHANNEL_LIBRARY',str(ROOT/'build/ran/libchn_emu.so'))}
        (ROOT/'results/gui-controlplane-offline.json').write_text(json.dumps(result, indent=2)+'\n')
        print(json.dumps(result, indent=2), flush=True)
    finally:
        if client:
            client.disconnect()
        stop.set()
        thread.join(timeout=5)
        assert not thread.is_alive()
    # Native fixture pthread/socket disappear when this test process exits.


if __name__ == '__main__':
    main()
