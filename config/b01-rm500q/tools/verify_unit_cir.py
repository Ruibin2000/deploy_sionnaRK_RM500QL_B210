#!/usr/bin/env python3
"""Exercise the actual CUDA .so on B01 buffers, without any SDR/modem access."""
import array
import ctypes as C
import json
from pathlib import Path
import struct
import time

ROOT = Path(__file__).resolve().parents[1]
lib = C.CDLL(str(ROOT/'build/ran/libchn_emu.so'))
lib.chn_emu_cuda_init.argtypes = [C.c_int, C.c_int, C.c_float, C.c_float]
lib.chn_emu_cuda_compute.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_int, C.c_char_p, C.c_void_p]
assert lib.chn_emu_cuda_init(1, 14, 0, 0) == 0
# The RK runtime intentionally bypasses the first 10 seconds after init.
time.sleep(10.2)
frame, slot = 460800, 23040
cases = []
for gain, offset, direction in [(1, 0, b'rx'), (1, frame-slot, b'tx'), (1, frame-12000, b'rx'), (2, frame-12000, b'tx')]:
    samples = array.array('h', ((i*37 % 6001)-3000 for i in range(frame*2)))
    original = samples.tobytes()
    cir = C.create_string_buffer(struct.pack('<fffHxx', 1.0, float(gain), 0.0, 0)*14)
    buffer = (C.c_int16*len(samples)).from_buffer(samples)
    lib.chn_emu_cuda_compute(buffer, slot, frame, 1668, 1644, offset, direction, cir)
    before = array.array('h'); before.frombytes(original)
    expected = before[:]
    for n in range(slot):
        index = (offset+n) % frame
        expected[index*2] *= gain
        expected[index*2+1] *= gain
    error = max(abs(a-b) for a, b in zip(samples, expected))
    assert error == 0, (gain, offset, direction, error)
    cases.append({'gain': gain, 'offset': offset, 'direction': direction.decode(), 'max_iq_error': error,
                  'slot_samples': slot, 'frame_samples': frame, 'fft': 1536, 'cp': 108, 'cp0': 132})
result = {'passed': True, 'uses_actual_cuda_library': True, 'rf_device_access': False,
          'covers_frame_wrap_and_outside_slot_preservation': True,
          'nonunit_gain_case_detects_bypass': True, 'cases': cases}
result['cuda_runtime_paths'] = sorted(set(line.split()[-1] for line in Path('/proc/self/maps').read_text().splitlines() if 'libcudart.so' in line))
runtime_version = lib.b01_chn_emu_cuda_runtime_version()
result['cuda_runtime_api_version'] = runtime_version
result['cuda_runtime_linkage'] = 'shared' if result['cuda_runtime_paths'] else 'static inside libchn_emu.so'
assert runtime_version == 13000
assert all('/cuda-13.0/' in x for x in result['cuda_runtime_paths'])
(ROOT/'results/unit-cir-gpu-buffer-test.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result, indent=2))
lib.chn_emu_cuda_shutdown()
