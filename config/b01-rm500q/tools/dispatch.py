#!/usr/bin/env python3
"""Explicit --stats selects E2 build; management follows the owned process record."""
import json
import argparse
import os
from pathlib import Path
import subprocess
import sys

import migrate


def main():
    os.umask(0o077)
    gain_parser = argparse.ArgumentParser(add_help=False)
    gain_parser.add_argument('--rx-gain-db',type=int,choices=[40,45,58])
    gain_parser.add_argument('--pusch-snr-db',type=int,choices=[15,20,25])
    gain_options, remaining = gain_parser.parse_known_args(sys.argv[1:])
    sys.argv[1:] = remaining
    explicit = '--stats' in sys.argv
    baseline_timing = '--baseline-timing' in sys.argv
    legacy_loader = '--legacy-cir-loader' in sys.argv
    sys.argv[:] = [x for x in sys.argv if x not in ['--stats','--baseline-timing','--legacy-cir-loader']]
    action = sys.argv[1] if len(sys.argv) > 1 else ''
    record = migrate.ROOT/'logs/gnb-process.json'
    previous_e2 = False
    if record.exists():
        previous_e2 = json.loads(record.read_text())['argv'][0] in [str(migrate.ROOT/'build/ran-e2/nr-softmodem'),str(migrate.ROOT/'build/ran-rt/nr-softmodem')]
    use_stats = explicit or (previous_e2 and action not in ['start', 'gnb-start', 'core-start'])
    if (gain_options.rx_gain_db is not None or gain_options.pusch_snr_db is not None) and not use_stats:
        raise ValueError('Use --stats with an explicit RX gain/SNR experiment')
    if use_stats:
        import stats_runtime
        import realtime_profile
        tuned = not baseline_timing
        rx_gain_db,pusch_snr_db = realtime_profile.select_settings(
            gain_options.rx_gain_db,gain_options.pusch_snr_db,tuned=tuned)
        use_rt_build = not legacy_loader
        if previous_e2 and action not in ['start','gnb-start','core-start']:
            recorded_argv = json.loads(record.read_text())['argv']
            tuned = realtime_profile.is_tuned_configuration(recorded_argv)
            rx_gain_db,pusch_snr_db = realtime_profile.recorded_settings(recorded_argv)
            if gain_options.rx_gain_db is not None and gain_options.rx_gain_db != rx_gain_db:
                raise ValueError('Requested RX gain differs from the recorded gNB; stop before switching')
            if gain_options.pusch_snr_db is not None and gain_options.pusch_snr_db != pusch_snr_db:
                raise ValueError('Requested PUSCH target differs from the recorded gNB; stop before switching')
            use_rt_build = recorded_argv[0] == str(migrate.ROOT/'build/ran-rt/nr-softmodem')
        stats_runtime.activate(migrate,tuned=tuned,use_rt_build=use_rt_build,rx_gain_db=rx_gain_db,pusch_snr_db=pusch_snr_db)
        if action in ['start', 'gnb-start'] and '--stage' not in sys.argv:
            sys.argv += ['--stage', 'live-cir']
    migrate.main()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = migrate.redact(str(exc))
        migrate.save('results/failure-'+migrate.stamp()+'.json', {'utc': migrate.stamp(), 'error': error})
        print(error, file=sys.stderr)
        sys.exit(1)
