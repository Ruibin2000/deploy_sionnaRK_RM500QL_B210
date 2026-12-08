"""Measured MAC/E2 samples; rate deltas never use MAC TBS or invented values."""
import time

RATE_SOURCE = 'MAC LCID>=4 RLC-PDU bytes; excludes MAC padding/HARQ retx; includes RLC headers/possible RLC retx'


class Measurements:
    def __init__(self):
        self.previous = {}
        self.latest = None

    def update(self, timestamp_us, rows):
        active={int(row['rnti']) for row in rows}
        self.previous={rnti:sample for rnti,sample in self.previous.items() if rnti in active}
        output = []
        for raw in rows:
            rnti = int(raw['rnti'])
            dl, ul = int(raw['dl_bytes']), int(raw['ul_bytes'])
            old = self.previous.get(rnti)
            if old and timestamp_us <= old[0]:
                continue
            if old and timestamp_us-old[0] < 100000:
                continue
            valid = old is not None and dl >= old[1] and ul >= old[2]
            dt = (timestamp_us-old[0])/1e6 if old else 0
            self.previous[rnti] = (timestamp_us, dl, ul)
            row = {key: raw[key] for key in ['rnti', 'mcs_down', 'mcs_up', 'bler_down', 'bler_up', 'num_prbs_down', 'num_prbs_up']}
            row.update(ue_id=f'RNTI {rnti:04x}',
                       dl_data_bearer_bytes=dl, ul_data_bearer_bytes=ul, rate_valid=valid,
                       rate_source=RATE_SOURCE)
            for key in ['pusch_snr_up', 'pucch_snr_up']:
                if key in raw:
                    row[key] = raw[key]
            if valid:
                row.update(goodput_down=(dl-old[1])*8e-6/dt, goodput_up=(ul-old[2])*8e-6/dt)
            output.append(row)
        if not rows:
            self.previous.clear()
        if output or not rows:
            self.latest = {'msg_type': 'ue_stats_report', 'timestamp': timestamp_us//1000,
                           'measurement_timestamp_us': timestamp_us, 'UE_stats': output,
                           'rate_source': RATE_SOURCE, 'is_fake': False}

    def payload(self, now=None):
        now = time.time() if now is None else now
        if self.latest is None:
            return {'msg_type': 'ue_stats_report', 'timestamp': int(now*1000), 'stats_status': 'waiting', 'UE_stats': [], 'is_fake': False}
        age = max(0, int(now*1000)-self.latest['timestamp'])
        if age > 1000:
            return {'msg_type': 'ue_stats_report', 'timestamp': int(now*1000), 'stats_status': 'stale',
                    'last_indication_timestamp': self.latest['timestamp'], 'data_age_ms': age, 'UE_stats': [], 'is_fake': False}
        return dict(self.latest, stats_status='live' if self.latest['UE_stats'] else 'no_ue', data_age_ms=age)
