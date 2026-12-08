"""Configure the shared lifecycle for the separate E2-enabled build."""
import hashlib
import json
from pathlib import Path

import e2_services
from workspace_paths import python_executable


def activate(base, tuned=True, use_rt_build=True, rx_gain_db=None, pusch_snr_db=None):
    import realtime_profile
    rx_gain_db,pusch_snr_db = realtime_profile.select_settings(rx_gain_db,pusch_snr_db,tuned=tuned)
    root = base.ROOT
    old_config = root/'gnb.conf'
    suffix = ('\ne2_agent = { near_ric_ip_addr = "127.0.0.1"; sm_dir = "'+str(root/'build/e2-install/lib/flexric')+'/"; };\n').encode()
    expected = old_config.read_bytes()+suffix
    config = root/'gnb.e2.conf'
    if config.read_bytes() != expected or hashlib.sha256(old_config.read_bytes()).hexdigest() != base.CONFIG_SHA:
        raise ValueError('E2 config must equal frozen B01 radio config plus the exact loopback E2 section')
    base.BUILD = root/'build/ran-e2'
    if tuned and use_rt_build:
        base.BUILD = root/'build/ran-rt'
    base.CONFIG = config
    base.CONFIG_SHA = hashlib.sha256(expected).hexdigest()
    if tuned:
        import realtime_profile
        import mps_runtime
        base.CONFIG_SHA = realtime_profile.validate(rx_gain_db,pusch_snr_db)
        base.CONFIG = realtime_profile.TUNED_CONFIGS[(rx_gain_db,pusch_snr_db)]
        base.RX_GAIN_DB = float(rx_gain_db)
        base.GNB_OPTIONS = list(realtime_profile.GNB_OPTIONS)
        base.GNB_ENV = mps_runtime.environment('gnb',inherit=False)
        base.GNB_CPUSET = set(realtime_profile.GNB_SERVICE_CPUS)
    original_verify, original_start, original_stop, original_live_verify = base.verify_files, base.gnb_start, base.gnb_stop, base.verify

    def verify_files():
        value = original_verify()
        e2_services.verify_lock()
        if tuned:
            realtime_profile.validate(rx_gain_db,pusch_snr_db)
            if use_rt_build:realtime_profile.artifacts()
            if (rx_gain_db,pusch_snr_db) == realtime_profile.DEFAULT_SETTINGS:
                realtime_profile.verify_working_baseline()
        return value

    def start(stage):
        verify_files()
        if tuned:
            base.GNB_OPTIONS=list(realtime_profile.GNB_OPTIONS)
            if use_rt_build and stage in ['ldpc','unit-cir','live-cir']:
                libraries=['ldpc']
                if stage in ['unit-cir','live-cir']:
                    libraries+=['chn_emu','cir_zmq' if stage=='live-cir' else 'cir_file']
                for library in libraries:
                    base.GNB_OPTIONS+=['--loader.'+library+'.shlibpath',str(base.BUILD)]
        if not base.core_ready():
            raise ValueError('Start the B01 core before the E2 gNB')
        if tuned:
            realtime_profile.topology()
            mps_runtime.start()
        e2_services.ric_start()
        try:
            original_start(stage)
            if tuned and stage!='minimal':
                record=base.gnb_state()
                membership=mps_runtime.require_client(record['pid'])
                base.save('results/mps-gnb-membership.json',{'pid':record['pid'],'clients':membership,'utc':base.stamp()})
            e2_services.xapp_start()
        except Exception:
            e2_services.stop()
            if base.gnb_state():
                original_stop()
            raise

    def stop():
        if tuned:
            mps_runtime.stop_gui()
        e2_services.stop('xapp')
        original_stop()
        e2_services.stop('ric')
        if tuned:
            mps_runtime.stop()

    def live_verify():
        original_live_verify()
        if base.gnb_state():
            if tuned and base.gnb_state().get('stage')!='minimal':
                mps_runtime.require_client(base.gnb_state()['pid'])
            if set(e2_services.state())!={'ric','xapp'}:
                raise ValueError('Owned RIC/xApp are not both running')
            text=base.checked([str(python_executable()),str(root/'tools/stats_snapshot.py')],timeout=10)
            base.save('results/e2-fresh-stats.json',json.loads(text))
            print('Fresh real xApp statistics also verified on localhost5558.')

    base.verify_files, base.gnb_start, base.gnb_stop = verify_files, start, stop
    base.verify=live_verify
