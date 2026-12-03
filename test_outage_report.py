import unittest

from demo.outage_report import build_outage_report
from web_server import load_scenarios


class OutageReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = load_scenarios()["outage"]

    def test_requires_existing_alert(self):
        for step in (0, 1, 2, 6):
            with self.subTest(step=step), self.assertRaises(ValueError):
                build_outage_report(self.scenario, step)

    def test_snapshot_stops_at_selected_step(self):
        for step in (3, 4, 5):
            with self.subTest(step=step):
                report = build_outage_report(self.scenario, step)
                for event_id in ("E06", "E07", "E08"):
                    self.assertIn(event_id, report)
                self.assertEqual(step >= 4, "E10" in report)
                self.assertEqual(step == 5, "E11" in report)
                self.assertEqual(step == 5, "0 мин 30 с" in report)

    def test_rejects_other_scenario(self):
        with self.assertRaises(ValueError):
            build_outage_report(load_scenarios()["reserve"], 1)
