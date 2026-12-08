"""Portable workspace checks without Docker, CUDA, modem access, or RF."""
import importlib.util
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('workspace_bootstrap',ROOT/'scripts/bootstrap.py')
bootstrap=importlib.util.module_from_spec(spec);spec.loader.exec_module(bootstrap)


class WorkspaceTests(unittest.TestCase):
    def fixture(self, directory):
        root=Path(directory)/'clone with spaces';root.mkdir()
        (root/'scripts').mkdir()
        shutil.copyfile(ROOT/'scripts/bootstrap.py',root/'scripts/bootstrap.py')
        shutil.copyfile(ROOT/'references.lock.json',root/'references.lock.json')
        shutil.copytree(ROOT/'config/b01-rm500q',root/'config/b01-rm500q',
            ignore=shutil.ignore_patterns('build','logs','secrets','results','validation','local','__pycache__'))
        return root

    def child(self, root, code):
        subprocess.run([sys.executable,'-c',code],cwd=root,check=True)

    def test_private_initialization_preserves_existing_values_and_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            root=self.fixture(temp);profile=root/'config/b01-rm500q'
            with patch.object(bootstrap,'PROFILE',profile):
                bootstrap.initialize_private()
                path=profile/'secrets/sim_credentials.env'
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
                path.write_text('LOCAL_SENTINEL=keep\n')
                bootstrap.initialize_private()
                self.assertEqual(path.read_text(),'LOCAL_SENTINEL=keep\n')

    def test_relocated_clone_renders_its_own_paths_and_radio_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root=self.fixture(temp)
            self.child(root,"import sys; sys.path.insert(0,'scripts'); import bootstrap as b; b.initialize_private(); b.render_configs('TESTB210')")
            profile=root/'config/b01-rm500q'
            text=(profile/'gnb.rt.rx45.snr25.conf').read_text()
            self.assertIn('serial=TESTB210',text)
            self.assertIn(str(profile/'build/e2-install/lib/flexric')+'/',text)
            self.assertIn('pusch_TargetSNRx10          = 250',text)
            self.assertIn('att_rx         = 25',text)
            self.assertNotIn('/home/nyu/',text)

    def test_existing_b01_reference_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            parent=Path(temp);native=parent/'native';(native/'baselines/B01').mkdir(parents=True)
            manifest=native/'baselines/B01/manifest.json';manifest.write_text('{"sentinel":true}\n')
            reference=parent/'reference';reference.symlink_to(native,target_is_directory=True)
            with patch.object(bootstrap,'REF',reference):self.assertFalse(bootstrap.prepare_reference())
            self.assertEqual(manifest.read_text(),'{"sentinel":true}\n')
            self.assertEqual(len(list(native.rglob('*'))),3)

    def test_changed_reference_is_refused_without_reset_or_fetch(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);pin=bootstrap.PINS['sionna-rk'];(root/pin['path']).mkdir(parents=True)
            with patch.object(bootstrap,'ROOT',root),patch.object(bootstrap,'output',side_effect=[pin['commit'],' M file']),patch.object(bootstrap,'run') as mutation:
                with self.assertRaisesRegex(ValueError,'local changes'):bootstrap.fetch('sionna-rk')
                mutation.assert_not_called()

    def test_host_lock_manifest_verifies_local_lock_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root=self.fixture(temp)
            code="""
import sys
sys.path.insert(0,'scripts')
import bootstrap as b
local=b.PROFILE/'local'; local.mkdir()
for name in ('software.lock.json','e2-software.lock.json','rt-software.lock.json'):
    (local/name).write_text('{"host":"fixture"}\\n')
b.freeze_host()
sys.path.insert(0,str(b.PROFILE/'tools'))
import realtime_profile
realtime_profile.verify_working_baseline()
"""
            self.child(root,code)


if __name__=='__main__':unittest.main()
