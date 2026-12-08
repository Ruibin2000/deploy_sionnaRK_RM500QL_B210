#!/usr/bin/env python3
"""Read one fresh real GUI statistics payload from this profile's publisher."""
import json
import time
from sionna_rt_gui.srk_stats_client import UEStatsSubscriber, ReceiveResult


def main():
    sub=UEStatsSubscriber();sub.connect('127.0.0.1',5558,topic='ue_stats')
    try:
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            status,payload=sub.try_receive()
            if status==ReceiveResult.SUCCESS and payload.get('stats_status')=='live' and not payload.get('is_fake',False):
                if payload['UE_stats'] and all(x.get('rate_valid') for x in payload['UE_stats']):
                    print(json.dumps(payload,indent=2));return
            time.sleep(.02)
        raise ValueError('No fresh real UE statistics on localhost5558')
    finally:sub.disconnect()


if __name__=='__main__':main()
