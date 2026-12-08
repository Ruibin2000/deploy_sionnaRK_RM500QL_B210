#!/usr/bin/env python3
"""Provision only the supplied SIM into this workspace's OAI database."""
import json, os, sys
from pathlib import Path
import yaml
from baseline import ROOT, COMPOSE, credentials, envfile, run, save, stamp, redact

def quote(v): return "'"+str(v).replace('\\','\\\\').replace("'","''")+"'"
def insert(table,values,preserve=()):
    cols=','.join('`'+k+'`' for k in values)
    vals=','.join(quote(v) for v in values.values())
    changes=','.join('`'+k+'`=VALUES(`'+k+'`)' for k in values if k not in preserve)
    return f'INSERT INTO `{table}` ({cols}) VALUES ({vals}) ON DUPLICATE KEY UPDATE {changes};\n'
def main():
    os.umask(0o077); v=credentials()
    # Persisted SQL sequence numbers are retained on repeated provisioning.
    sl={'sst':int(v['SST'])}
    if v.get('SD'): sl['sd']=v['SD'].upper()
    plmn=v['MCC']+v['MNC']; imsi=v['IMSI']
    sql='START TRANSACTION;\n'
    sql+=insert('AuthenticationSubscription',{'ueid':imsi,'authenticationMethod':'5G_AKA','encPermanentKey':v['K'].upper(),'protectionParameterId':v['K'].upper(),'sequenceNumber':json.dumps({'sqn':'000000000000','sqnScheme':'NON_TIME_BASED','lastIndexes':{'ausf':0}}),'authenticationManagementField':v['AUTH_AMF'].upper(),'algorithmId':'milenage','encOpcKey':v['OP_OR_OPC'].upper(),'supi':imsi},preserve=('sequenceNumber',))
    qos={'5qi':9,'arp':{'priorityLevel':15,'preemptCap':'NOT_PREEMPT','preemptVuln':'PREEMPTABLE'}}
    dnn={v['DNN']:{'pduSessionTypes':{'defaultSessionType':'IPV4','allowedSessionTypes':['IPV4']},'sscModes':{'defaultSscMode':'SSC_MODE_1','allowedSscModes':['SSC_MODE_1']},'5gQosProfile':qos,'sessionAmbr':{'uplink':'20Mbps','downlink':'20Mbps'}}}
    sql+=insert('SessionManagementSubscriptionData',{'ueid':imsi,'servingPlmnid':plmn,'singleNssai':json.dumps(sl),'dnnConfigurations':json.dumps(dnn)})
    sql+=insert('AccessAndMobilitySubscriptionData',{'ueid':imsi,'servingPlmnid':plmn,'subscribedUeAmbr':json.dumps({'uplink':'20Mbps','downlink':'20Mbps'}),'nssai':json.dumps({'defaultSingleNssais':[sl],'singleNssais':[sl]})})
    sql+='COMMIT;\n'
    p=run(COMPOSE+['exec','-T','mysql','sh','-c','MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -u root oai_db'],input=sql,timeout=30)
    if p.returncode: raise ValueError('Subscriber database update failed: '+redact(p.stderr))
    cfg=yaml.safe_load((ROOT/'configs/core/core-config.template.yaml').read_text())
    cfg['snssais']=[sl]
    for row in cfg['amf']['served_guami_list']: row.update(mcc=v['MCC'],mnc=v['MNC'])
    cfg['amf']['plmn_support_list']=[dict(mcc=v['MCC'],mnc=v['MNC'],tac=7,nssai=[sl])]
    cfg['smf']['smf_info']['sNssaiSmfInfoList']=[dict(sNssai=sl,dnnSmfInfoList=[dict(dnn=v['DNN'])])]
    cfg['smf']['local_subscription_infos'][0].update(single_nssai=sl,dnn=v['DNN'])
    cfg['upf']['upf_info']['sNssaiUpfInfoList']=[dict(sNssai=sl,dnnUpfInfoList=[dict(dnn=v['DNN'])])]
    cfg['dnns'][0]['dnn']=v['DNN']
    (ROOT/'configs/core/core-config.template.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False))
    cfg['database']['password']=envfile(ROOT/'secrets/core.env')['MYSQL_PASSWORD']
    # Write in place so existing read-only bind mounts retain the same inode.
    path=ROOT/'secrets/core-config.yaml'; path.write_text(yaml.safe_dump(cfg,sort_keys=False)); path.chmod(0o600)
    save('results/subscriber-provisioned.private.json',{'timestamp_utc':stamp(),'imsi':imsi,'plmn':plmn,'dnn':v['DNN'],'slice':sl,'note':'SIM not changed; existing database SQN preserved. Restart core NFs to load configuration.'})
    print('Actual subscriber provisioned. Restart the workspace core before radio experiments.')

if __name__=='__main__':
    try: main()
    except (ValueError,OSError) as e: print(redact(str(e)),file=sys.stderr); sys.exit(1)
