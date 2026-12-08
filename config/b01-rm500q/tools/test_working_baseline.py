"""Baseline selection/locking tests; never starts radio, QMI, GUI or traffic."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import dispatch
import realtime_profile as profile
import stats_runtime


class WorkingBaselineTests(unittest.TestCase):
    def dispatch_settings(self, arguments, recorded=(45,25)):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'logs').mkdir()
            argv=[str(root/'build/ran-rt/nr-softmodem'),
                  '-O',str(profile.TUNED_CONFIGS[recorded])]
            (root/'logs/gnb-process.json').write_text(json.dumps({'argv':argv}))
            with patch.object(sys,'argv',['run',*arguments]), \
                 patch.object(dispatch.migrate,'ROOT',root), \
                 patch.object(stats_runtime,'activate') as activate, \
                 patch.object(dispatch.migrate,'main') as lifecycle:
                dispatch.main()
                lifecycle.assert_called_once()
                return activate.call_args.kwargs

    def test_default_stats_start_uses_frozen_45_25_baseline(self):
        selected=self.dispatch_settings(['start','--stats','--stage','live-cir'])
        self.assertEqual((selected['rx_gain_db'],selected['pusch_snr_db']),(45,25))

    def test_legacy_timing_keeps_original_58_15(self):
        selected=self.dispatch_settings(['start','--stats','--baseline-timing'])
        self.assertFalse(selected['tuned'])
        self.assertEqual((selected['rx_gain_db'],selected['pusch_snr_db']),(58,15))

    def test_explicit_old_experiments_keep_their_original_meaning(self):
        self.assertEqual(profile.select_settings(40,None),(40,15))
        self.assertEqual(profile.select_settings(None,20),(40,20))
        self.assertEqual(profile.select_settings(58,None),(58,15))
        with self.assertRaises(ValueError):profile.select_settings(45,20)

    def test_management_follows_recorded_profile_after_default_changes(self):
        selected=self.dispatch_settings(['stop'],recorded=(40,15))
        self.assertEqual((selected['rx_gain_db'],selected['pusch_snr_db']),(40,15))

    def test_working_profile_changes_only_rx_attenuation_and_pusch_target(self):
        reference=profile.configuration(58,15).splitlines()
        working=profile.configuration().splitlines()
        differences=[(a,b) for a,b in zip(reference,working) if a!=b]
        self.assertEqual(len(reference),len(working))
        self.assertEqual(differences,[
            (b'  pusch_TargetSNRx10          = 150;',b'  pusch_TargetSNRx10          = 250;'),
            (b'  att_rx         = 12;',b'  att_rx         = 25;')])

    def test_frozen_manifest_rejects_modified_files_and_external_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);baseline=root/'baseline';baseline.mkdir()
            config=root/'working.conf';config.write_text('frozen')
            manifest={'name':profile.BASELINE_NAME,'default_settings':[45,25],
                'sha256':{'working.conf':hashlib.sha256(config.read_bytes()).hexdigest()}}
            path=baseline/'manifest.json';path.write_text(json.dumps(manifest))
            with patch.object(profile,'ROOT',root),patch.object(profile,'BASELINE_DIRECTORY',baseline):
                profile.verify_working_baseline()
                config.write_text('modified')
                with self.assertRaises(ValueError):profile.verify_working_baseline()
                manifest['sha256']={'../outside':'not-read'}
                path.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):profile.verify_working_baseline()


if __name__=='__main__':unittest.main()
