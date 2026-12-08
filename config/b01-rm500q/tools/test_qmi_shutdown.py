import unittest
from unittest.mock import patch
from qmi_data import stop_recorded_network


class QmiShutdownTests(unittest.TestCase):
    def test_disconnected_service_never_reuses_invalidated_cid(self):
        with patch('qmi_data.qmi', return_value="Connection status: 'disconnected'") as command:
            stop_recorded_network('/dev/test', {'cid': '1', 'handle': '2'})
        command.assert_called_once_with('/dev/test', '--wds-get-packet-service-status')

    def test_stale_handle_can_be_cleaned_only_after_confirmed_disconnected(self):
        with patch('qmi_data.qmi', side_effect=["Connection status: 'connected'", ValueError('NoEffect'), "Connection status: 'disconnected'"]):
            stop_recorded_network('/dev/test', {'cid': '1', 'handle': '2'})

    def test_live_unknown_or_unreadable_status_retains_state(self):
        for status in ["Connection status: 'connected'", 'Unknown', ValueError('Transport error')]:
            with self.subTest(status=status), patch('qmi_data.qmi', side_effect=["Connection status: 'connected'", ValueError('NoEffect'), status]):
                with self.assertRaises(ValueError):
                    stop_recorded_network('/dev/test', {'cid': '1', 'handle': '2'})


if __name__ == '__main__': unittest.main()
