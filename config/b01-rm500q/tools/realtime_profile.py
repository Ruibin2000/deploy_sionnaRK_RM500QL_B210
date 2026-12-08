"""Reviewed timing/placement overlay; frozen B01 RF bytes stay untouched."""
from pathlib import Path
import hashlib
import os
import json

from baseline import ROOT
from workspace_paths import LOCAL, load_lock

GNB_CPUS = [5,6,7,8,9,15,16,17,18,19]
GNB_SERVICE_CPUS = [13,14]
MPS_CPUS = [0,1,2,3,4]
GUI_CPUS = [10,11,12]
RX_GAIN_CONFIGS = {58: ROOT/'gnb.rt.conf', 40: ROOT/'gnb.rt.rx40.conf'}
TUNED_CONFIGS = {(gain,15):path for gain,path in RX_GAIN_CONFIGS.items()}
for snr in [20,25]:
    TUNED_CONFIGS[(40,snr)] = ROOT/f'gnb.rt.rx40.snr{snr}.conf'
TUNED_CONFIGS[(45,25)] = ROOT/'gnb.rt.rx45.snr25.conf'
DEFAULT_SETTINGS = (45,25)
BASELINE_NAME = 'RK-RX45-SNR25-20261208'
BASELINE_DIRECTORY = ROOT/'baselines'/BASELINE_NAME
GNB_OPTIONS = ['--thread-pool','15,16,17,18,19',
               '--log_config.global_log_options','level,nocolor,time']


def select_settings(rx_gain_db=None, pusch_snr_db=None, tuned=True):
    if rx_gain_db is None and pusch_snr_db is None:
        settings = DEFAULT_SETTINGS if tuned else (58,15)
    else:
        if rx_gain_db is None:
            rx_gain_db = {15:58,20:40,25:45}[pusch_snr_db]
        if pusch_snr_db is None:
            pusch_snr_db = {40:15,45:25,58:15}[rx_gain_db]
        settings = (rx_gain_db,pusch_snr_db)
    if settings not in TUNED_CONFIGS or (not tuned and settings != (58,15)):
        raise ValueError('Unsupported RX/SNR profile; baseline timing requires58/15dB')
    return settings


def configuration(rx_gain_db=DEFAULT_SETTINGS[0], pusch_snr_db=DEFAULT_SETTINGS[1]):
    if (rx_gain_db,pusch_snr_db) not in TUNED_CONFIGS:
        raise ValueError('Supported RX/SNR profiles are58/15,40/15,40/20,40/25 and45/25dB')
    text=(ROOT/'gnb.e2.conf').read_text()
    edits=[('    gNB_name  =  "gNB-OAI";','    gNB_name  =  "gNB-OAI";\n    min_rxtxtime = 8;'),
           ('  ofdm_offset_divisor   = 8; #set this to UINT_MAX for offset 0',
            '  ofdm_offset_divisor   = 8; #set this to UINT_MAX for offset 0\n  L1_rx_thread_core = 5;\n  L1_tx_thread_core = 6;'),
           ('  time_src = "internal";', '  time_src = "internal";\n  ru_thread_core = 7;\n  tp_cores = [8,9];\n  sl_ahead = 8;')]
    for old,new in edits:
        if text.count(old)!=1:raise ValueError('Unexpected frozen configuration context for timing overlay')
        text=text.replace(old,new)
    if rx_gain_db != 58:
        old = '  att_rx         = 12;'
        if text.count(old) != 1:
            raise ValueError('Unexpected B01 RX attenuation context')
        # Actual UHD gain = max_rxgain114 - att_rx - calibration44.
        attenuation = 114 - 44 - rx_gain_db
        text = text.replace(old, f'  att_rx         = {attenuation};')
    if pusch_snr_db != 15:
        old = '  pusch_TargetSNRx10          = 150;'
        if text.count(old) != 1:
            raise ValueError('Unexpected B01 PUSCH target SNR context')
        text = text.replace(old, f'  pusch_TargetSNRx10          = {pusch_snr_db * 10};')
    return text.encode()


def validate(rx_gain_db=DEFAULT_SETTINGS[0], pusch_snr_db=DEFAULT_SETTINGS[1]):
    expected=configuration(rx_gain_db,pusch_snr_db)
    if TUNED_CONFIGS[(rx_gain_db,pusch_snr_db)].read_bytes()!=expected:
        raise ValueError('Tuned configuration differs from reviewed B01 timing overlay')
    return hashlib.sha256(expected).hexdigest()


def verify_working_baseline():
    path = ROOT/'local/baseline-manifest.json'
    manifest = json.loads((path if path.exists() else BASELINE_DIRECTORY/'manifest.json').read_text())
    if manifest['name'] != BASELINE_NAME or tuple(manifest['default_settings']) != DEFAULT_SETTINGS:
        raise ValueError('Working baseline identity/defaults differ from the frozen manifest')
    for name,digest in manifest['sha256'].items():
        path = ROOT/name
        if name in ('software.lock.json','e2-software.lock.json','rt-software.lock.json') and (ROOT/'local'/name).exists():
            path = ROOT/'local'/name
        if not path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError('Working baseline manifest path leaves the profile')
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Frozen RK working baseline file changed: '+name)
    return manifest


def is_tuned_configuration(argv):
    return any(str(path) in argv for path in TUNED_CONFIGS.values())


def recorded_rx_gain(argv):
    return recorded_settings(argv)[0]


def recorded_settings(argv):
    matches = [settings for settings,path in TUNED_CONFIGS.items() if str(path) in argv]
    if len(matches) > 1:
        raise ValueError('Ambiguous recorded RX gain/SNR configuration')
    return matches[0] if matches else (58,15)


def artifacts():
    lock=load_lock('rt-software.lock.json')
    if hashlib.sha256((ROOT/'patches/cir-zmq-realtime.patch').read_bytes()).hexdigest()!=lock['patch_sha256']:
        raise ValueError('RT CIR patch differs from the built artifact')
    for name,digest in lock['sha256'].items():
        path=ROOT/name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('RT artifact changed: '+name)
        if path.name != 'libcir_zmq.so':
            original=ROOT/'build/ran-e2'/path.name
            if path.read_bytes()!=original.read_bytes():
                raise ValueError('Unexpected artifact change outside the CIR loader: '+name)


def topology():
    if not set(GNB_CPUS+GNB_SERVICE_CPUS+MPS_CPUS+GUI_CPUS)<=os.sched_getaffinity(0):
        raise ValueError('Required Spark CPU IDs are unavailable')
    high=[int(Path(f'/sys/devices/system/cpu/cpu{cpu}/cpu_capacity').read_text()) for cpu in GNB_CPUS]
    low=[int(Path(f'/sys/devices/system/cpu/cpu{cpu}/cpu_capacity').read_text()) for cpu in GUI_CPUS]
    if min(high)<=max(low):raise ValueError('CPU topology no longer matches reviewed Spark performance/GUI placement')
