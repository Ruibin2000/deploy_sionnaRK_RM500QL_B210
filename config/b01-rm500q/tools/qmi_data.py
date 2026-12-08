#!/usr/bin/env python3
"""Manage only this workspace's QMI session and a test-peer /32 route."""
import argparse, ipaddress, json, os, re, sys
from pathlib import Path
from baseline import ROOT, credentials, rf_gate, at_commands, run, save, stamp, redact

STATE=ROOT/'secrets/qmi-session.json'
QMI_OPTIONS=['-p']
def checked(cmd):
    p=run(cmd,timeout=90)
    if p.returncode: raise ValueError(redact(p.stderr or p.stdout))
    return p.stdout
def discover():
    found=[]
    for p in Path('/sys/class/usbmisc').glob('cdc-wdm*'):
        d=(p/'device').resolve()
        vendor=d.parent/'idVendor'; product=d.parent/'product'
        if vendor.exists() and vendor.read_text().strip()=='2c7c' and product.exists() and 'RM500Q' in product.read_text():
            nets=list((d/'net').glob('*'))
            if len(nets)==1: found.append((str(Path('/dev')/p.name),nets[0].name,str(d)))
    if len(found)!=1: raise ValueError('Expected one RM500Q QMI controller and network interface')
    return found[0]
def qmi(device,*args): return checked(['qmicli','-d',device,*QMI_OPTIONS,*args])
def field(text,name):
    m=re.search(re.escape(name)+r":[^\S\r\n]*(?:'([^'\r\n]+)'|([^\r\n]+))",text)
    if not m: raise ValueError('QMI output missing '+name)
    return (m[1] if m[1] is not None else m[2]).strip()
def stop_recorded_network(device,session):
    # Query with a new client first: a CID invalidated by radio failure can
    # time out before a stop request reaches the modem.
    status=qmi(device,'--wds-get-packet-service-status')
    if "Connection status: 'disconnected'" in status:
        print('Recorded QMI session already inactive; packet-service disconnected verified.')
        return
    try:
        qmi(device,'--client-cid='+session['cid'],'--wds-stop-network='+session['handle'])
    except ValueError:
        # Radio failure can invalidate the recorded handle before shutdown.
        # Permit local cleanup only after a fresh query proves it is inactive.
        status=qmi(device,'--wds-get-packet-service-status')
        if "Connection status: 'disconnected'" not in status:
            raise ValueError('Recorded QMI stop failed and packet service is active or unknown; retaining its local state')
        print('Recorded QMI session already inactive; packet-service disconnected verified.')
def disconnect(s):
    device,iface,sysdev=discover()
    if device!=s['device'] or sysdev!=s['sys_device']: raise ValueError('QMI device identity changed; inspect before stopping a session')
    stop_recorded_network(device,s)
    if s.get('route_added'): checked(['ip','route','del',s['peer']+'/32','dev',iface])
    if s.get('address_added'): checked(['ip','address','del',s['address'],'dev',iface])
    checked(['ip','link','set',iface,'down'])
    qmi(device,'--wda-set-data-format=link-layer-protocol='+s['old_format']+',ul-protocol='+s['old_ul']+',dl-protocol='+s['old_dl'])
    qmi(device,'--set-expected-data-format='+s['old_expected'])
    STATE.unlink(missing_ok=True)
    print('Stopped only the recorded QMI handle and removed its recorded address/peer route.')
def main():
    global QMI_OPTIONS
    os.umask(0o077)
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['connect','disconnect']); p.add_argument('--peer',default='192.168.79.135'); p.add_argument('--direct',action='store_true',help='Exclusive controller access without qmi-proxy'); args=p.parse_args()
    if args.direct: QMI_OPTIONS=[]
    if os.geteuid()!=0: raise ValueError('Run this script with sudo; cdc-wdm0 and link setup require administrator access')
    if args.action=='disconnect':
        if not STATE.exists(): print('No workspace QMI session recorded'); return
        saved=json.loads(STATE.read_text())
        if saved.get('qmi_direct'): QMI_OPTIONS=[]
        disconnect(saved); return
    rf_gate(); v=credentials()
    if STATE.exists(): raise ValueError('A workspace QMI session is already recorded; inspect it before reconnecting')
    r=at_commands(['AT+C5GREG?'])
    if not re.search(r'\+C5GREG:\s*\d,[15](?:\D|$)',r[0]['response']): raise ValueError('Modem is not registered')
    device,iface,sysdev=discover(); peer=str(ipaddress.IPv4Address(args.peer))
    if args.direct and run(['fuser',device]).stdout.strip(): raise ValueError('QMI controller is in use; direct access refused')
    link=json.loads(checked(['ip','-j','address','show','dev',iface]))[0]
    if link.get('addr_info') or 'UP' in link.get('flags',[]): raise ValueError('Interface is already in use; refusing to replace its configuration')
    if json.loads(checked(['ip','-j','route','show','exact',peer+'/32'])): raise ValueError('A test-peer route already exists; refusing to replace it')
    state=qmi(device,'--wds-get-packet-service-status')
    if "Connection status: 'disconnected'" not in state: raise ValueError('QMI connection is active or unknown; refusing to affect another session')
    fmt=qmi(device,'--wda-get-data-format')
    old_format=field(fmt,'Link layer protocol')
    old_ul=field(fmt,'Uplink data aggregation protocol'); old_dl=field(fmt,'Downlink data aggregation protocol')
    expected=qmi(device,'--get-expected-data-format')
    old_expected='raw-ip' if 'raw-ip' in expected else '802-3' if '802-3' in expected else None
    if old_expected is None: raise ValueError('Unknown kernel data format')
    qmi(device,'--wda-set-data-format=link-layer-protocol=raw-ip,ul-protocol=disabled,dl-protocol=disabled')
    qmi(device,'--set-expected-data-format=raw-ip')
    out=qmi(device,'--wds-start-network=apn='+v['DNN']+',ip-type=4','--client-no-release-cid')
    s={'qmi_direct':args.direct,'device':device,'interface':iface,'sys_device':sysdev,'peer':peer,'cid':field(out,'CID'),'handle':field(out,'Packet data handle'),'old_format':old_format,'old_ul':old_ul,'old_dl':old_dl,'old_expected':old_expected,'route_added':False,'address_added':False}
    save('secrets/qmi-session.json',s)
    settings=qmi(device,'--client-cid='+s['cid'],'--client-no-release-cid','--wds-get-current-settings')
    save('logs/qmi-settings-'+stamp()+'.private.json',{'settings':settings,'state':s})
    address=str(ipaddress.IPv4Address(field(settings,'IPv4 address')))
    # Raw-IP uses a host address and only this peer route, never a host default route.
    s['address']=address+'/32'
    checked(['ip','address','add',s['address'],'dev',iface]); s['address_added']=True; save('secrets/qmi-session.json',s)
    checked(['ip','link','set',iface,'up'])
    checked(['ip','route','add',peer+'/32','dev',iface,'src',address]); s['route_added']=True; save('secrets/qmi-session.json',s)
    save('logs/qmi-connect-'+stamp()+'.private.json',{'settings':settings,'state':s})
    print('QMI session configured with a dedicated test-peer route. Use interface '+iface+' for bound traffic tests.')

if __name__=='__main__':
    try: main()
    except (ValueError,OSError) as e:
        print(redact(str(e)),file=sys.stderr)
        if STATE.exists(): print('A session is recorded; use disconnect_ue_data.sh to clean up only that session.',file=sys.stderr)
        sys.exit(1)
