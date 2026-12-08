#!/usr/bin/env python3
"""Create this host's core from public templates and local private SIM input."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import yaml

ROOT=Path(__file__).resolve().parents[1]
PROFILE=ROOT/'config/b01-rm500q'
sys.path.insert(0,str(PROFILE/'tools'))
from baseline import credentials, envfile, redact
from workspace_paths import B01, python_executable
from bootstrap import reference_manifest, freeze_host


def execute(argv):
    subprocess.run(list(map(str,argv)),check=True)


def main():
    os.umask(0o077)
    if not (B01/'workspace-reference.json').exists():
        raise ValueError('This host reuses the independently frozen B01/core. Provisioning is unnecessary and will not modify that reference.')
    if subprocess.run(['pgrep','-x','nr-softmodem'],capture_output=True).returncode==0:
        raise ValueError('Stop the experiment before provisioning the core')
    values=credentials()
    private=PROFILE/'secrets'
    env=private/'core.env'
    if not env.exists():
        env.write_text('MYSQL_DATABASE=oai_db\nMYSQL_USER=oai_baseline\nMYSQL_PASSWORD='+secrets.token_hex(24)+'\nMYSQL_ROOT_PASSWORD='+secrets.token_hex(24)+'\n')
        env.chmod(0o600)
    cfg=yaml.safe_load((B01/'configs/core/core-config.template.yaml').read_text())
    slice={'sst':int(values['SST'])}
    if values.get('SD'):slice['sd']=values['SD'].upper()
    cfg['snssais']=[slice]
    for row in cfg['amf']['served_guami_list']:row.update(mcc=values['MCC'],mnc=values['MNC'])
    cfg['amf']['plmn_support_list']=[dict(mcc=values['MCC'],mnc=values['MNC'],tac=7,nssai=[slice])]
    cfg['smf']['smf_info']['sNssaiSmfInfoList']=[dict(sNssai=slice,dnnSmfInfoList=[dict(dnn=values['DNN'])])]
    cfg['smf']['local_subscription_infos'][0].update(single_nssai=slice,dnn=values['DNN'])
    cfg['upf']['upf_info']['sNssaiUpfInfoList']=[dict(sNssai=slice,dnnUpfInfoList=[dict(dnn=values['DNN'])])]
    cfg['dnns'][0]['dnn']=values['DNN']
    cfg['database']['password']=envfile(env)['MYSQL_PASSWORD']
    generated=private/'core-config.yaml'
    generated.write_text(yaml.safe_dump(cfg,sort_keys=False));generated.chmod(0o600)
    compose=['docker','compose','-p','oai-b210-rm500q','-f',B01/'configs/core/compose.yaml']
    execute([*compose,'config','--quiet'])
    execute([*compose,'pull'])
    execute([*compose,'up','-d','--wait','--wait-timeout','240'])
    execute([python_executable(),B01/'tools/provision_subscriber.py'])
    # The provisioner preserves database SQN and updates the public-value template
    # in the ignored local reference. Refresh its file checks explicitly.
    reference_manifest()
    freeze_host()
    execute([*compose,'restart',*['oai-'+n for n in ('nrf','udr','udm','ausf','amf','smf','upf')]])
    execute([*compose,'up','-d','--wait','--wait-timeout','240'])
    print('Core provisioned; existing subscriber sequence numbers retained. No RF started.')


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        print(redact(str(exc)),file=sys.stderr);sys.exit(1)
