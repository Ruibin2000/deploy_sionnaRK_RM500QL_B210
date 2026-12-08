"""Resolve external references and per-host locks without a fixed home path."""
import json
import os
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1]
WORKSPACE = PROFILE.parents[1]
B01 = Path(os.environ.get('RK_B01_BASELINE', WORKSPACE/'references/oai-b01')).resolve()
LOCAL = PROFILE/'local'


def venv_directory():
    directory = Path(os.environ.get('RK_VENV', WORKSPACE/'.venv')).expanduser()
    return (directory if directory.is_absolute() else WORKSPACE/directory).absolute()


def python_executable():
    # Keep the venv interpreter path: resolving its symlink would select the
    # system interpreter and lose the virtual environment.
    executable = venv_directory()/'bin/python'
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError('Selected environment has no executable Python: '+str(executable))
    return executable


def load_lock(name):
    path = LOCAL/name
    return json.loads((path if path.exists() else PROFILE/name).read_text())


def usrp_serial():
    import re
    match = re.search(r'sdr_addrs\s*=\s*"[^"\n]*serial=([^,"\n]+)', (PROFILE/'gnb.conf').read_text())
    if not match:
        raise ValueError('The local gNB configuration needs an explicit B210 serial')
    return match[1]
