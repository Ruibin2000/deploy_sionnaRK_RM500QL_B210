#!/usr/bin/env python3
"""Replay recorded real GUI samples and verify ranges and freshness handling."""
from collections import defaultdict
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from sionna_rt_gui.config import load_config
from sionna_rt_gui.srk_demo import SrkDemo
from sionna_rt_gui.srk_stats_client import STATS_FIELDS_NAMES, STATS_FIELDS_RANGES

import gui_stats

ROOT = Path(__file__).resolve().parents[1]


def main():
    gui_stats.configure()
    widget = object.__new__(SrkDemo)
    widget.cfg = load_config(str(ROOT/'gui.yaml')).srk_demo
    widget.main = SimpleNamespace(animation_config=SimpleNamespace(playing=False))
    widget.stats_history = defaultdict(lambda: pd.DataFrame(columns=['ue_id', 'is_fake']+list(STATS_FIELDS_NAMES)))
    widget.stats_baselines_reference_timestamp = None
    source = ROOT/'validation/e2-stats/gui-samples.jsonl'
    if not source.exists():
        source = ROOT/'results/e2-live-gui-samples.jsonl'
    reports = [json.loads(line) for line in source.read_text().splitlines()]
    original = widget.process_ue_stats
    for report in reports:
        assert report['is_fake'] is False
        gui_stats.consume(widget, report, original)
    assert widget.stats_history
    maxima = {key: max(row.get(key, 0) for report in reports for row in report['UE_stats'])
              for key in ['goodput_down', 'goodput_up', 'num_prbs_down', 'num_prbs_up']}
    for key, value in maxima.items():
        assert STATS_FIELDS_RANGES[key][1] >= value
    snr_path = ROOT/'validation/e2-stats/snr-snapshot.json'
    if not snr_path.exists():
        snr_path = ROOT/'results/e2-snr-snapshot.json'
    if snr_path.exists():
        snr = json.loads(snr_path.read_text())
        gui_stats.consume(widget, snr, original)
        assert any(df['pusch_snr_up'].notna().any() for df in widget.stats_history.values())
        assert all(df['pusch_snr_down'].isna().all() for df in widget.stats_history.values())
    received = widget.b01_stats_received_at
    assert not gui_stats.expire(widget, received+1.4)
    assert widget.stats_history
    assert gui_stats.expire(widget, received+1.6)
    assert not widget.stats_history
    gui_stats.consume(widget, reports[-1], original)
    gui_stats.consume(widget, {'stats_status': 'stale'}, original)
    assert not widget.stats_history
    result = {'passed': True, 'actual_recorded_samples': len(reports), 'maxima': maxima,
              'adaptive_rate_ranges': {key: STATS_FIELDS_RANGES[key] for key in ['goodput_down', 'goodput_up']},
              'prb_range': [0, 106], 'no_packet_timeout_s': 1.5, 'stale_payload_clears_history': True,
              'gui_window_opened': False, 'e2_snr_replayed': snr_path.exists()}
    (ROOT/'results/e2-gui-replay.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
