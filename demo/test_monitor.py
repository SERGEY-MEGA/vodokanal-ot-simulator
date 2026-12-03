"""Проверки учебных правил и обработки журнала."""
import json
import tempfile
import unittest
from pathlib import Path

from monitor import correlate, read_events

FIXTURES = Path(__file__).parent


class MonitorTests(unittest.TestCase):
    def correlate_rows(self, rows):
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "test.jsonl"
            journal.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            return correlate(read_events(journal))

    def exercise(self):
        return [json.loads(line) for line in (FIXTURES / "exercise.jsonl").read_text().splitlines()]

    def test_normal_has_no_alerts(self):
        self.assertEqual(correlate(read_events(FIXTURES / "normal.jsonl")), [])

    def test_exercise_has_expected_alerts_and_evidence(self):
        alerts = correlate(read_events(FIXTURES / "exercise.jsonl"))
        self.assertEqual(
            [(alert["rule"], alert["evidence"]) for alert in alerts],
            [
                ("UC-01", ["E01", "E02", "E03", "E04"]),
                ("UC-02", ["E05"]),
                ("UC-03", ["E06", "E07", "E08"]),
            ],
        )
        self.assertEqual(alerts[-1]["time"], "2026-12-02T07:16:00+00:00")

    def test_sorting_and_duplicate_rows(self):
        rows = self.exercise()
        self.assertEqual(self.correlate_rows(rows), self.correlate_rows([*reversed(rows), rows[8]]))

    def test_correlations_do_not_cross_sites(self):
        rows = self.exercise()
        for row in rows:
            if row["id"] in {"E03", "E07"}:
                row["site"] = "NS-02"
        self.assertEqual([alert["rule"] for alert in self.correlate_rows(rows)], ["UC-02"])

    def test_second_channel_recovers_before_telemetry_goes_stale(self):
        rows = [row for row in self.exercise() if row["id"] in {"E06", "E07", "E08", "E10"}]
        rows[-1]["timestamp"] = "2026-12-02T10:15:45+03:00"
        self.assertEqual(self.correlate_rows(rows), [])

    def test_login_at_five_minute_boundary(self):
        rows = [row for row in self.exercise() if row["id"] in {"E01", "E02", "E03", "E04"}]
        rows[-1]["timestamp"] = "2026-12-02T10:15:00+03:00"
        self.assertEqual(self.correlate_rows(rows)[0]["rule"], "UC-01")
        rows[-1]["timestamp"] = "2026-12-02T10:15:01+03:00"
        self.assertEqual(self.correlate_rows(rows), [])

    def test_window_does_not_authorize_another_actor(self):
        rows = [row for row in self.exercise() if row["id"] in {"N03", "N04"}]
        rows[-1]["actor"] = "other-demo"
        self.assertEqual(self.correlate_rows(rows)[0]["evidence"], ["N03", "N04"])

    def test_rejects_timestamp_without_timezone(self):
        row = self.exercise()[0]
        row["timestamp"] = "2026-12-02T10:00:00"
        with self.assertRaisesRegex(ValueError, "строка 1.*часовой пояс"):
            self.correlate_rows([row])

    def test_rejects_conflicting_id(self):
        row = self.exercise()[0]
        changed = {**row, "actor": "another-demo"}
        with self.assertRaisesRegex(ValueError, "строка 2.*повторён"):
            self.correlate_rows([row, changed])


if __name__ == "__main__":
    unittest.main()
