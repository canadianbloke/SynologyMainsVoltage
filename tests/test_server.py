import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import server

HEAD = "timestamp,status,input_v,output_v,battery_pct,load_pct,runtime_s\n"


def row(ts, v="245.0", status="OL"):
    return f"2026-01-01 {ts},{status},{v},{v},100,0,7200\n"


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / "ups_log.csv"
        self.db = Path(self.tmp.name) / "v.db"

    def load(self, text):
        self.log.write_text(HEAD + text, encoding="utf-8")
        with closing(server.connect(self.db)) as con:
            return server.import_log(con, self.log)

    def report(self):
        with closing(server.connect(self.db)) as con:
            return server.report(con, "input", date(2026, 1, 1), date(2026, 1, 2), 250, 220)

    def test_import_twice_adds_nothing_and_skips_bad_lines(self):
        text = row("00:00:01") + "rubbish\n" + "2026-01-01 00:01:01,UNREACHABLE,,,,,\n" + row("00:02:01")[:-9]
        self.assertEqual(self.load(text), 2)
        self.assertEqual(self.load(text), 0)

    def test_history_survives_log_rotation(self):
        self.load(row("00:00:01"))
        self.log.replace(self.log.with_name("ups_log.csv.1"))
        self.assertEqual(self.load(row("00:01:01")), 1)
        self.assertEqual(self.report()["days"][0]["n"], 2)

    def test_unreachable_is_missing_not_zero(self):
        self.load(row("00:00:01") + "2026-01-01 00:01:01,UNREACHABLE,,,,,\n")
        self.assertEqual(self.report()["days"][0]["hist"], [(245.0, 1)])
        self.assertEqual(self.report()["days"][1], {"d": "2026-01-02", "n": 0})

    def test_events(self):
        self.load(row("00:00:01") + row("00:01:01", "254.0") + row("00:02:01", "255.0") + row("00:03:01")
                  + row("00:04:01", "215.0", "OB DISCHRG") + row("00:05:01") + row("01:05:01"))
        found = {}
        for e in self.report()["events"]:
            found.setdefault(e["type"], []).append(e)
        self.assertEqual([(e["v"], e["start"][11:], e["end"][11:]) for e in found["high"]],
                         [(255.0, "00:01:01", "00:02:01")])
        self.assertEqual(found["low"][0]["v"], 215.0)
        self.assertEqual(len(found["battery"]), 1)
        self.assertEqual(found["gap"][0]["cause"], "off")
        self.assertEqual(len(found["jump"]), 4)


if __name__ == "__main__":
    unittest.main()
