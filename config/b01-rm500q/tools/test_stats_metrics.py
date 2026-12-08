import unittest
from stats_metrics import Measurements


def row(dl=0, ul=0):
    return {'rnti': 100, 'dl_bytes': dl, 'ul_bytes': ul, 'mcs_down': 12, 'mcs_up': 9,
            'bler_down': .01, 'bler_up': .02, 'num_prbs_down': 106, 'num_prbs_up': 8}


class MeasurementTests(unittest.TestCase):
    def test_first_sample_has_no_invented_rate(self):
        m=Measurements();m.update(1000000,[row(100,200)])
        sample=m.payload(1)['UE_stats'][0]
        self.assertFalse(sample['rate_valid']);self.assertNotIn('goodput_down',sample)
        self.assertEqual(sample['mcs_down'],12)

    def test_measured_bytes_and_native_timestamps_define_mbps(self):
        m=Measurements();m.update(1000000,[row()]);m.update(1100000,[row(12500,25000)])
        s=m.payload(1.1)['UE_stats'][0]
        self.assertAlmostEqual(s['goodput_down'],1.0);self.assertAlmostEqual(s['goodput_up'],2.0)
        self.assertEqual(s['num_prbs_down'],106)

    def test_short_interval_and_out_of_order_do_not_refresh_measurement(self):
        m=Measurements();m.update(1000000,[row()]);m.update(1050000,[row(100,100)]);m.update(999999,[row()])
        self.assertEqual(m.latest['measurement_timestamp_us'],1000000)

    def test_reset_is_unknown_instead_of_negative_or_large_rate(self):
        m=Measurements();m.update(1000000,[row(100000,100000)]);m.update(1100000,[row(10,20)])
        self.assertFalse(m.latest['UE_stats'][0]['rate_valid'])
        self.assertNotIn('goodput_down',m.latest['UE_stats'][0])

    def test_stale_and_no_ue_clear_data(self):
        m=Measurements();m.update(1000000,[row()])
        s=m.payload(3);self.assertEqual(s['stats_status'],'stale');self.assertEqual(s['UE_stats'],[])
        self.assertEqual(s['last_indication_timestamp'],1000)
        m.update(4000000,[]);self.assertEqual(m.payload(4)['stats_status'],'no_ue')
        self.assertEqual(m.previous,{})

    def test_simultaneous_rntis_do_not_merge_gui_histories(self):
        m=Measurements();other=dict(row(),rnti=200)
        m.update(1000000,[row(),other])
        labels=[ue['ue_id'] for ue in m.latest['UE_stats']]
        self.assertEqual(len(set(labels)),2)
        m.update(1100000,[other])
        self.assertNotIn(100,m.previous)


if __name__=='__main__':unittest.main()
