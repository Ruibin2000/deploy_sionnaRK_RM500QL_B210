"""Small adapter used by the portable core subscriber provisioner."""
import importlib.util
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
WORKSPACE=Path(__file__).resolve().parents[3]
TOOLS=WORKSPACE/'config/b01-rm500q/tools'
sys.path.insert(0,str(TOOLS))
spec=importlib.util.spec_from_file_location('workspace_profile_util',TOOLS/'baseline.py')
util=importlib.util.module_from_spec(spec);spec.loader.exec_module(util)
COMPOSE=['docker','compose','-p','oai-b210-rm500q','-f',str(ROOT/'configs/core/compose.yaml')]
credentials=util.credentials
envfile=util.envfile
run=util.run
redact=util.redact
stamp=util.stamp


def save(name,value):
    path=ROOT/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n')
    if os.geteuid()==0:os.chown(path,ROOT.stat().st_uid,ROOT.stat().st_gid)
