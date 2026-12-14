"""Check that the UPS log on the Synology drive can be read. Changes nothing."""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
log = Path(json.loads((ROOT / "config.local.json").read_text(encoding="utf-8"))["ups_log"])
try:
    with log.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
except OSError as e:
    sys.exit(f"Cannot read {log}: {e}")
if not rows:
    sys.exit(f"{log} has no readings")

volts = [float(r["input_v"]) for r in rows if r["input_v"]]
if not volts:
    sys.exit(f"{log} has rows but no voltage readings")
last = datetime.fromisoformat(rows[-1]["timestamp"])
print(f"Log: {log}")
print(f"Rows: {len(rows)}, from {rows[0]['timestamp']} to {rows[-1]['timestamp']}")
print(f"With a voltage: {len(volts)}. Without (UPS unreachable): {len(rows) - len(volts)}")
print(f"Input voltage: lowest {min(volts)} V, highest {max(volts)} V")
age = datetime.now() - last
if age.total_seconds() > 600:
    print(f"WARNING: the last reading is {age} old. The UPS logger may have stopped.")
