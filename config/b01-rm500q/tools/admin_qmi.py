#!/usr/bin/env python3
"""Restricted Docker root helper for the workspace QMI script; RAN stays native."""
import argparse,glob,os,subprocess,sys,ipaddress
from pathlib import Path
from baseline import ROOT,redact,stamp
from qmi_data import discover

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('action',choices=['connect','disconnect']);p.add_argument('--peer',default='192.168.79.135');a=p.parse_args()
    peer=str(ipaddress.IPv4Address(a.peer));device,iface,_=discover()
    ports=glob.glob('/dev/serial/by-id/usb-Quectel_RM500Q-GL_*-if02-port0')
    if len(ports)!=1:raise ValueError('Expected one target AT port')
    raw=(Path('/sys/class/net')/iface/'qmi/raw_ip').resolve(strict=True)
    image='oaisoftwarealliance/trf-gen-cn5g:latest@sha256:3f9ab2e401d2a010b568e78db087b5d1526b8756f1056087939116f6138340a6'
    cmd=['docker','run','--rm','--network','host','--pid','host','--read-only','--cap-drop','ALL']
    for cap in ['SYS_CHROOT','NET_ADMIN','DAC_OVERRIDE','CHOWN']:cmd+=['--cap-add',cap]
    cmd+=['--device',device,'--device',os.path.realpath(ports[0]),'--mount','type=bind,src=/,dst=/host,readonly','--mount',f'type=bind,src={ROOT},dst=/host{ROOT}','--mount',f'type=bind,src={raw},dst=/host{raw}','--entrypoint','/usr/sbin/chroot',image,'/host','/usr/bin/python3',str(ROOT/'tools/qmi_data.py'),a.action,'--peer',peer,'--direct']
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=180)
    log=ROOT/'logs'/('qmi-admin-'+stamp()+'.private.log');log.write_text(result.stdout+result.stderr)
    print(redact(result.stdout+result.stderr));return result.returncode

if __name__=='__main__':sys.exit(main())
