#!/usr/bin/env python3
"""Query the native CIR endpoint, or explicitly restore a zero-noise unit CIR."""
import argparse
import json
import sys

import zmq


def check_config(cfg):
    expected = {'msg_type': 'config_res', 'num_taps': 48, 'num_ofdm_symbols_per_slot': 14,
                'fft_size': 1536, 'subcarrier_spacing': 30000, 'frequency': 3600000000}
    if any(cfg.get(k) != v for k, v in expected.items()):
        raise ValueError('CIR endpoint does not match B01/48-tap GUI mode: '+json.dumps(cfg))


def unit_message(cfg):
    symbols, taps = cfg['num_ofdm_symbols_per_slot'], cfg['num_taps']
    return {'msg_type': 'cir', 'sigma_scaling': 1.0, 'sigma_max': 0.0,
            'norms': [1.0]*symbols, 'taps': ([1.0, 0.0]+[0.0]*(2*(taps-1)))*symbols,
            'tap_indices': list(range(taps))*symbols}


def exchange(action, endpoint, timeout_ms):
    context = zmq.Context()
    sock = context.socket(zmq.REQ)
    sock.setsockopt(zmq.LINGER, 0)
    sock.setsockopt(zmq.SNDTIMEO, timeout_ms)
    sock.setsockopt(zmq.RCVTIMEO, timeout_ms)
    try:
        sock.connect(endpoint)
        sock.send_json({'msg_type': 'config_req'})
        config = sock.recv_json()
        check_config(config)
        result = {'endpoint': endpoint, 'configuration': config, 'action': action}
        if action == 'unit':
            sock.send_json(unit_message(config))
            response = sock.recv_json()
            if response.get('msg_type') != 'cir_ack':
                raise ValueError('Unit CIR was not acknowledged: '+json.dumps(response))
            result['reply'] = response
            result['unit_gain'] = 1
            result['delay_samples'] = 0
            result['added_noise_std'] = 0
        return result
    finally:
        sock.close()
        context.term()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['config', 'unit'])
    parser.add_argument('--endpoint', choices=['tcp://127.0.0.1:5555', 'tcp://127.0.0.1:5556'], default='tcp://127.0.0.1:5555')
    parser.add_argument('--timeout-ms', type=int, default=2000)
    args = parser.parse_args()
    try:
        print(json.dumps(exchange(args.action, args.endpoint, args.timeout_ms), indent=2))
    except (ValueError, zmq.ZMQError) as exc:
        parser.exit(1, str(exc)+'\n')


if __name__ == '__main__':
    main()
