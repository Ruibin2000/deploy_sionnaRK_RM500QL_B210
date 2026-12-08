import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mps_runtime as mps


class MpsOwnershipTests(unittest.TestCase):
    def record(self,path):
        row={'pipe':str(mps.PIPE),'daemon':{'pid':123,'ticks':'456','uid':os.getuid(),'exe':'/usr/bin/python3'}}
        path.write_text(json.dumps(row))
        return row

    def test_exec_transition_requires_same_pid_start_time_and_uid(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'owner.json';row=self.record(path)
            running=dict(row['daemon'],exe=mps.CONTROL)
            with patch.object(mps,'RECORD',path),patch.object(mps,'process',return_value=running),patch.object(mps,'save'):
                self.assertEqual(mps.owned()['daemon'],running)
            with patch.object(mps,'RECORD',path),patch.object(mps,'process',return_value=dict(running,ticks='999')),patch.object(mps,'save') as save:
                self.assertIsNone(mps.owned());save.assert_not_called()

    def test_stop_refuses_to_quit_server_with_live_clients(self):
        with patch.object(mps,'owned',return_value={'daemon':{}}),patch.object(mps,'clients',return_value={'99':[123]}),patch.object(mps,'control') as command:
            with self.assertRaises(ValueError):mps.stop()
            command.assert_not_called()

    def test_gui_membership_cannot_be_inferred_from_environment(self):
        with patch.object(mps,'clients',return_value={'99':[123]}):
            with self.assertRaises(ValueError):mps.require_client(124)

    def test_gnb_environment_override_preserves_pinned_loader_paths(self):
        with patch.dict(os.environ,{'LD_LIBRARY_PATH':'unrelated','CUDA_MPS_PIPE_DIRECTORY':'/unrelated'}):
            overrides=mps.environment('gnb',inherit=False)
            self.assertNotIn('LD_LIBRARY_PATH',overrides)
            self.assertEqual(overrides['CUDA_MPS_PIPE_DIRECTORY'],str(mps.PIPE))


if __name__=='__main__':unittest.main()
