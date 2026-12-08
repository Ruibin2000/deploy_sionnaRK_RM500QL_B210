#!/usr/bin/env python3
"""Operator-started CIR relay/recorder. No SDR access or CIR generation.

--zero-added-noise forces sigma_max=0 and sigma_scaling=1. The positive
scaling avoids the current CUDA kernel's 0/0 when a symbol has norm=0.
Both finite positive norms and zero norms then produce exactly zero added noise.
Only GUI requests are forwarded; starting/stopping this relay does not reset CIR.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import sys
import threading
import time

import zmq


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def reject_constant(value):
    raise ValueError(f'Non-finite JSON number: {value}')


def transform(raw, zero_added_noise):
    message = json.loads(raw, parse_constant=reject_constant)
    if not isinstance(message, dict) or not isinstance(message.get('msg_type'), str):
        raise ValueError('Expected a JSON object with msg_type.')
    if message['msg_type'] != 'cir':
        return raw, message, None
    for key in ['sigma_scaling', 'sigma_max', 'norms', 'taps', 'tap_indices']:
        if key not in message:
            raise ValueError(f'CIR missing {key}.')
    for key in ['sigma_scaling', 'sigma_max']:
        if not isinstance(message[key], (int, float)) or isinstance(message[key], bool) or not math.isfinite(message[key]):
            raise ValueError(f'CIR {key} must be a finite number.')
    for key in ['norms', 'taps', 'tap_indices']:
        if not isinstance(message[key], list):
            raise ValueError(f'CIR {key} must be a list.')
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in message[key]):
            raise ValueError(f'CIR {key} contains invalid numeric values.')
    if any(n < 0 or (n == 0 and math.copysign(1, n) < 0) for n in message['norms']):
        raise ValueError('CIR norms must be nonnegative.')
    requested_noise = {k: message[k] for k in ['sigma_scaling', 'sigma_max']}
    if not zero_added_noise:
        return raw, message, requested_noise  # Preserve exact bytes for control runs.
    applied = dict(message)
    applied['sigma_scaling'] = 1.0
    applied['sigma_max'] = 0.0
    encoded = json.dumps(applied, allow_nan=False, separators=(',', ':')).encode()
    return encoded, applied, requested_noise


def cir_metrics(message):
    norms, taps, indices = message['norms'], message['taps'], message['tap_indices']
    count = len(norms)
    if not count or len(indices) % count or len(taps) != 2 * len(indices):
        return {'shape_valid': False, 'norms_count': count, 'taps_count': len(taps), 'indices_count': len(indices)}
    ntaps = len(indices) // count
    powers, delay_spans, rms_delays, beyond_cp = [], [], [], []
    for sym in range(count):
        entries = []
        for tap in range(ntaps):
            j = sym * ntaps + tap
            power = taps[2*j] ** 2 + taps[2*j+1] ** 2
            if power > 0:
                entries.append((indices[j], power))
        total = sum(p for _, p in entries)
        powers.append(total)
        if not total:
            delay_spans.append(0.0); rms_delays.append(0.0); beyond_cp.append(0.0)
            continue
        first, last = min(d for d, _ in entries), max(d for d, _ in entries)
        mean = sum(d*p for d, p in entries) / total
        delay_spans.append(last-first)
        rms_delays.append(math.sqrt(sum(p*(d-mean)**2 for d, p in entries)/total))
        # Descriptive only: CP108 samples belongs to B01 FFT1536/SCS30k.
        beyond_cp.append(sum(p for d, p in entries if d-first > 108)/total)
    return {'shape_valid': True, 'symbols': count, 'taps_per_symbol': ntaps,
            'norm_min': min(norms), 'norm_max': max(norms), 'zero_norm_symbols': sum(n == 0 for n in norms),
            'tap_power_per_symbol': powers, 'zero_tap_power_symbols': sum(p == 0 for p in powers),
            'max_tap_index': max(indices, default=0), 'delay_span_samples_per_symbol': delay_spans,
            'rms_delay_samples_per_symbol': rms_delays, 'energy_after_first_path_plus108_fraction': beyond_cp}


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.stream = gzip.open(self.path, 'wt', encoding='utf-8', compresslevel=1)

    def write(self, event):
        self.stream.write(json.dumps(event, allow_nan=False, separators=(',', ':')) + '\n')
        self.stream.flush()

    def close(self):
        self.stream.close()


def serve(listen, upstream, capture_dir, *, zero_added_noise=False, timeout_ms=2000,
          stop=None, ready=None, context=None):
    stop = stop or threading.Event()
    own_context = context is None
    context = context or zmq.Context()
    directory = Path(capture_dir)
    directory.mkdir(parents=True, exist_ok=True)
    journal = Journal(directory / 'messages.jsonl.gz')
    front = context.socket(zmq.REP)
    front.setsockopt(zmq.LINGER, 0)
    front.setsockopt(zmq.SNDTIMEO, timeout_ms)
    front.setsockopt(zmq.MAXMSGSIZE, 8 * 1024 * 1024)
    back = None
    seq, cir_count = 0, 0

    def connect_back():
        sock = context.socket(zmq.REQ)
        sock.setsockopt(zmq.LINGER, 0)
        sock.setsockopt(zmq.SNDTIMEO, timeout_ms)
        sock.setsockopt(zmq.RCVTIMEO, timeout_ms)
        sock.connect(upstream)
        return sock

    try:
        front.bind(listen)
        back = connect_back()
        status = {'state': 'ready', 'listen': front.getsockopt_string(zmq.LAST_ENDPOINT),
                  'upstream': upstream, 'zero_added_noise': zero_added_noise, 'utc': utc_now()}
        (directory / 'relay-ready.json').write_text(json.dumps(status, indent=2) + '\n')
        journal.write({'event': 'start', **status})
        if ready:
            ready(status)
        while not stop.is_set():
            if not front.poll(200, zmq.POLLIN):
                continue
            raw = front.recv()
            seq += 1
            received_ns = time.monotonic_ns()
            try:
                forwarded, message, requested_noise = transform(raw, zero_added_noise)
            except (ValueError, TypeError, UnicodeError) as error:
                reply = {'msg_type': 'error', 'error': 'CIR relay invalid request', 'details': str(error)}
                journal.write({'event': 'invalid_request', 'seq': seq, 'utc': utc_now(), 'error': str(error),
                               'raw_sha256': hashlib.sha256(raw).hexdigest()})
                front.send_json(reply)
                continue
            is_cir = message['msg_type'] == 'cir'
            event = {'event': 'request', 'seq': seq, 'utc': utc_now(), 'received_monotonic_ns': received_ns,
                     'original_sha256': hashlib.sha256(raw).hexdigest(),
                     'forwarded_sha256': hashlib.sha256(forwarded).hexdigest(), 'message': message}
            if is_cir:
                event.update(requested_noise=requested_noise, metrics=cir_metrics(message))
                cir_count += 1
            journal.write(event)  # Write the intended message before touching the upstream server.
            forwarded_ns = time.monotonic_ns()
            timed_out = False
            try:
                back.send(forwarded)
                response = back.recv()
            except zmq.Again:
                timed_out = True
                back.close()
                back = connect_back()
                response = json.dumps({'msg_type': 'error', 'error': 'CIR relay upstream timeout',
                                       'details': 'No automatic retry; upstream may already have applied this request.'}).encode()
            replied_ns = time.monotonic_ns()
            try:
                reply = json.loads(response)
            except (ValueError, UnicodeError):
                reply = {'msg_type': 'invalid_json_response'}
            accepted = is_cir and not timed_out and isinstance(reply, dict) and reply.get('msg_type') == 'cir_ack'
            journal.write({'event': 'response', 'seq': seq, 'utc': utc_now(), 'reply': reply,
                           'cir_acknowledged': accepted, 'upstream_timed_out': timed_out,
                           'prepare_and_record_ms': (forwarded_ns-received_ns)/1e6,
                           'upstream_roundtrip_ms': (replied_ns-forwarded_ns)/1e6})
            front.send(response)
            if is_cir and (cir_count == 1 or cir_count % 25 == 0):
                print(f'CIR #{cir_count}: sigma_max={message["sigma_max"]}, '
                      f'zero_norm_symbols={event["metrics"].get("zero_norm_symbols", "invalid")}, '
                      f'ack={accepted}', flush=True)
    finally:
        journal.close()
        front.close()
        if back is not None:
            back.close()
        if own_context:
            context.term()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--listen', default='tcp://127.0.0.1:5557')
    parser.add_argument('--upstream', default='tcp://127.0.0.1:5556')
    parser.add_argument('--capture-dir', type=Path, required=True)
    parser.add_argument('--zero-added-noise', action='store_true')
    args = parser.parse_args()
    if not args.listen.startswith('tcp://127.0.0.1:'):
        parser.error('Only a localhost frontend is supported.')
    os.umask(0o027)
    stop = threading.Event()
    for sig in [signal.SIGINT, signal.SIGTERM]:
        signal.signal(sig, lambda *_: stop.set())
    try:
        serve(args.listen, args.upstream, args.capture_dir, zero_added_noise=args.zero_added_noise, stop=stop)
    except (OSError, ValueError, zmq.ZMQError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
