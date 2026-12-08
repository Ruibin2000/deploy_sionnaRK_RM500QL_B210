"""Reviewed B01 utility logic, relocated to this independent RK profile."""
import datetime,fcntl,glob,json,math,os,re,subprocess,time
from pathlib import Path
from workspace_paths import usrp_serial
ROOT=Path(__file__).resolve().parents[1]
def stamp(): return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
def run(cmd, **kwargs):
    return subprocess.run(list(map(str,cmd)),text=True,capture_output=True,**kwargs)
def save(p,obj):
    p=ROOT/p; p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,indent=2)+'\n')
    if os.geteuid()==0: os.chown(p,ROOT.stat().st_uid,ROOT.stat().st_gid)
def envfile(p):
    if p.stat().st_mode & 0o077: raise ValueError(f'{p.name} must have mode 600')
    result={}
    for line in p.read_text().splitlines():
        line=line.strip()
        if not line or line.startswith('#'): continue
        k,sep,v=line.partition('=')
        if not sep or not re.fullmatch(r'[A-Z_]+',k): raise ValueError('Invalid credential field')
        result[k]=v.strip()
    return result
def credentials():
    v=envfile(ROOT/'secrets/sim_credentials.env')
    missing=[k for k in ['IMSI','MCC','MNC','MNC_LENGTH','K','OP_TYPE','OP_OR_OPC','AUTH_AMF','AUTH_ALGORITHM','DNN','SST'] if not v.get(k)]
    if missing: raise ValueError('Missing SIM fields: '+', '.join(missing))
    patterns={'IMSI':r'\d{15}','MCC':r'\d{3}','MNC':r'\d{2,3}','MNC_LENGTH':r'[23]','K':r'[a-fA-F0-9]{32}','OP_OR_OPC':r'[a-fA-F0-9]{32}','AUTH_AMF':r'[a-fA-F0-9]{4}','DNN':r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,99}'}
    for k,p in patterns.items():
        if not re.fullmatch(p,v[k]): raise ValueError('Invalid SIM field: '+k)
    if len(v['MNC'])!=int(v['MNC_LENGTH']) or not v['IMSI'].startswith(v['MCC']+v['MNC']): raise ValueError('SIM PLMN mismatch')
    if v['OP_TYPE'].upper()!='OPC': raise ValueError('This provisioning tool requires OPC; do not substitute OP for OPC')
    if v['AUTH_ALGORITHM'].upper()!='MILENAGE': raise ValueError('Only confirmed MILENAGE is supported here')
    if not 1<=int(v['SST'])<=255: raise ValueError('SST out of range')
    if v.get('SD') and not re.fullmatch(r'[0-9a-fA-F]{6}',v['SD']): raise ValueError('SD must be six hex digits or empty')
    audits=sorted((ROOT/'logs').glob('ue-audit-*.private.json'))
    if audits:
        q=json.loads(audits[0].read_text())['queries']
        cim=next((x['response'] for x in q if x['command']=='AT+CIMI'),'')
        ids=re.findall(r'(?m)^\s*(\d{15})\s*$',cim)
        if ids and ids[0]!=v['IMSI']: raise ValueError('Credentials IMSI differs from the audited SIM')
    return v
def redact(s):
    try: v=envfile(ROOT/'secrets/sim_credentials.env')
    except (OSError,ValueError): v={}
    try:
        v.update(envfile(ROOT/'secrets/core.env'))
    except (OSError,ValueError): pass
    for key in ['K','OP_OR_OPC','IMSI','MYSQL_PASSWORD','MYSQL_ROOT_PASSWORD']:
        if v.get(key): s=re.sub(re.escape(v[key]),'[REDACTED]',s,flags=re.I)
    s=re.sub(r'(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])','[HEX32 REDACTED]',s)
    return re.sub(r'(?<!\d)\d{14,22}(?!\d)','[IDENTIFIER REDACTED]',s)
def rf_gate():
    s=json.loads((ROOT/'secrets/rf_safety.json').read_text())
    approval_fields=['two_40db_branches_confirmed','module_ant3_confirmed','radiation_allowed_by_user','regulatory_authorization_confirmed']
    if s.get('hardware_replacement_pending'): raise ValueError('RF held: attenuator replacement is in progress')
    if all(s.get(k) is True for k in approval_fields) and s.get('lab_expert_approved_existing_rf_chain') is True and s.get('prior_link_budget_validated_by_user') is True:
        if s.get('usrp_serial')!=usrp_serial(): raise ValueError('Unexpected B210 serial')
        if s.get('maximum_requested_uhd_tx_gain_db',float('inf'))>70: raise ValueError('TX gain ceiling exceeds the user limit')
        return s
    fields=approval_fields+['limits_verified']
    if s.get('hardware_replacement_pending'): raise ValueError('RF held: attenuator replacement is in progress')
    bad=[x for x in fields if s.get(x) is not True]
    if bad: raise ValueError('RF held: '+', '.join(bad))
    if s.get('usrp_serial')!=usrp_serial(): raise ValueError('Unexpected B210 serial')
    numbers=['gnb_max_output_dbm','ue_max_output_dbm','dl_min_loss_db','ul_min_loss_db','leak_min_loss_db','ue_max_input_dbm','b210_max_input_dbm','minimum_margin_db']
    if any(not isinstance(s.get(k),(int,float)) or not math.isfinite(s[k]) for k in numbers): raise ValueError('Measured or documented worst-case RF budget is incomplete')
    if s['b210_max_input_dbm']>-15 or s['minimum_margin_db']<3: raise ValueError('Unsafe RF limit/margin')
    for tx,loss,limit in [('gnb_max_output_dbm','dl_min_loss_db','ue_max_input_dbm'),('ue_max_output_dbm','ul_min_loss_db','b210_max_input_dbm'),('gnb_max_output_dbm','leak_min_loss_db','b210_max_input_dbm')]:
        if s[limit]-(s[tx]-s[loss])<s['minimum_margin_db']: raise ValueError('RF input power margin fails: '+loss)
    return s

def at_commands(commands, timeout=5):
    from ue_audit import exchange
    import serial
    candidates=glob.glob('/dev/serial/by-id/usb-Quectel_RM500Q-GL_*-if02-port0')
    if len(candidates)!=1: raise ValueError('Expected exactly one target Quectel AT interface')
    path=candidates[0]
    # Do not contend with another process on an enumerated serial interface.
    owner=run(['fuser',os.path.realpath(path)])
    if owner.stdout.strip(): raise ValueError('AT port is owned by another process')
    entries=[]
    with (ROOT/'logs/ue-at.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with serial.Serial(path,115200,timeout=.2,exclusive=True) as port:
            for cmd in commands:
                result=exchange(port,cmd,timeout)
                entries.append({'command':cmd,'response':result})
                if 'ERROR' in result or not re.search(r'(?:^|\n)OK\s*(?:$|\n)',result):
                    save('logs/ue-command-'+stamp()+'.private.json',entries)
                    raise ValueError('AT command failed or timed out: '+cmd.split('=')[0])
    save('logs/ue-command-'+stamp()+'.private.json',entries)
    return entries
