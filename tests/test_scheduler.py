import unittest
from unittest.mock import patch

from image_collector.scheduler import ResourceScheduler


class SchedulerTests(unittest.TestCase):
    def test_scheduler_reduces_workers_under_load_and_recovers_when_idle(self):
        scheduler = ResourceScheduler(max_workers=4)
        with patch.object(scheduler, "_system_load", return_value=1.0):
            self.assertEqual(scheduler.refresh(), 3)
        with patch.object(scheduler, "_system_load", return_value=0.0):
            self.assertEqual(scheduler.refresh(), 4)

    def test_scheduler_uses_memory_and_network_signals(self):
        scheduler = ResourceScheduler(max_workers=4, memory_threshold=0.8, network_threshold_bps=100)
        with patch.object(scheduler, "_memory_fraction", return_value=0.9), patch.object(scheduler, "_network_rate", return_value=200):
            self.assertEqual(scheduler.refresh(), 3)


if __name__ == "__main__":
    unittest.main()
