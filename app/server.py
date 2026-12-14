"""Mains voltage report: copies the UPS log into a SQLite table and serves the report page.

Standard library only. Settings come from environment variables, or config.local.json on the PC.
The UPS log is only ever read.
"""
import csv
import json
import os
import sqlite3
import threading
import time
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
COLUMNS = {"input": "input_v", "output": "output_v"}
JUMP_V = 7          # two steps of the UPS's 3-4 V resolution, within about a minute
GAP_MIN = 10        # minutes without a voltage before it counts as a gap
IMPORT_EVERY = 60   # seconds


def settings():
    config = HERE.parent / "config.local.json"
    saved = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    return (
        Path(os.environ.get("UPS_LOG") or saved["ups_log"]),
        Path(os.environ.get("VOLTAGE_DB") or HERE.parent / "data" / "voltage.db"),
        os.environ.get("HOST", "127.0.0.1"),
        int(os.environ.get("PORT", "8765")),
    )


def number(text, top):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if 0 <= value <= top else None


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.execute(
        "CREATE TABLE IF NOT EXISTS readings (ts TEXT PRIMARY KEY, status TEXT, input_v REAL, output_v REAL,"
        " battery_pct REAL, load_pct REAL, runtime_s REAL) WITHOUT ROWID"
    )
    return con


def parse(log):
    """Yield table rows from one log file, skipping headers, damaged lines and a half-written last line."""
    text = log.read_text(encoding="utf-8", errors="replace")
    complete = text[: text.rfind("\n") + 1]
    for r in csv.reader(complete.splitlines()):
        if len(r) != 7:
            continue
        try:
            ts = datetime.strptime(r[0], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        yield (ts.isoformat(" "), r[1][:40], number(r[2], 500), number(r[3], 500),
               number(r[4], 100), number(r[5], 1000), number(r[6], 1e7))


def import_log(con, log):
    """Add new rows to the table. The logger keeps one older file (.1) when it starts a fresh log."""
    before = con.total_changes
    for f in (log.with_name(log.name + ".1"), log):
        if f.exists():
            con.executemany("INSERT OR IGNORE INTO readings VALUES (?,?,?,?,?,?,?)", parse(f))
    con.commit()
    return con.total_changes - before


def report(con, source, first, last, high, low):
    """Summarise a date range. Histograms are sent, so the page can recolour without asking again."""
    col = COLUMNS[source]
    rows = con.execute(
        f"SELECT ts, status, {col} FROM readings WHERE ts >= ? AND ts < ? ORDER BY ts",
        (first.isoformat(), (last + timedelta(1)).isoformat()),
    )
    days, slots, events = {}, [Counter() for _ in range(48)], []
    run = {"high": None, "low": None, "battery": None}
    prev = prev_v = None
    silent = 0

    def finish(kind):
        if run[kind]:
            events.append(run[kind])
            run[kind] = None

    for ts, status, v in rows:
        t = datetime.fromisoformat(ts)
        on_battery = "OB" in status.split()
        if on_battery:
            if run["battery"] is None:
                run["battery"] = {"type": "battery", "start": ts, "v": v}
            run["battery"]["end"] = ts
        else:
            finish("battery")
        if v is None:
            silent += 1
            continue
        near = prev is not None and (t - prev).total_seconds() <= 150
        if prev is not None and (t - prev).total_seconds() > GAP_MIN * 60:
            minutes = (t - prev).total_seconds() / 60
            cause = "unreachable" if silent > minutes / 2 else "off" if silent < minutes / 10 else "mixed"
            events.append({"type": "gap", "start": prev.isoformat(" "), "end": ts, "cause": cause})
        if near and abs(v - prev_v) >= JUMP_V:
            events.append({"type": "jump", "start": ts, "end": ts, "from": prev_v, "v": v})
        for kind, hit, worst in (("high", v >= high, max), ("low", v <= low, min)):
            if not (hit and near):
                finish(kind)
            if hit:
                if run[kind] is None:
                    run[kind] = {"type": kind, "start": ts, "v": v}
                run[kind].update(end=ts, v=worst(run[kind]["v"], v))
        d = days.setdefault(ts[:10], {"o": v, "hist": Counter(), "hours": {}, "tens": {}})
        d["c"] = v
        d["hist"][v] += 1
        d["hours"].setdefault(t.hour, []).append(v)
        d["tens"].setdefault(t.hour * 6 + t.minute // 10, []).append(v)
        slots[t.hour * 2 + t.minute // 30][v] += 1
        prev, prev_v, silent = t, v, 0
    for kind in run:
        finish(kind)

    out, d = [], first
    while d <= last:
        key, day = d.isoformat(), days.get(d.isoformat())
        if day is None:
            out.append({"d": key, "n": 0})
        else:
            tens = [sum(x) / len(x) for x in day["tens"].values() if len(x) >= 5]
            out.append({
                "d": key, "n": sum(day["hist"].values()), "o": day["o"], "c": day["c"],
                "hist": sorted(day["hist"].items()),
                "hours": [[round(sum(x) / len(x), 1), max(x), min(x)] if (x := day["hours"].get(h)) else None
                          for h in range(24)],
                "ten": [round(max(tens), 1), round(min(tens), 1)] if tens else None,
            })
        d += timedelta(1)
    events.sort(key=lambda e: e["start"], reverse=True)
    return {"days": out, "slots": [sorted(s.items()) for s in slots], "events": events}


def day_readings(con, source, day):
    rows = con.execute(
        f"SELECT ts, {COLUMNS[source]} FROM readings WHERE ts >= ? AND ts < ? ORDER BY ts",
        (day.isoformat(), (day + timedelta(1)).isoformat()),
    )
    return [[int(ts[11:13]) * 60 + int(ts[14:16]), v] for ts, v in rows]


class Handler(BaseHTTPRequestHandler):
    log_path = db_path = None

    def do_GET(self):
        url = urlsplit(self.path)
        try:
            if url.path == "/":
                return self.send(200, "text/html; charset=utf-8", (HERE / "index.html").read_bytes())
            if url.path not in ("/api/report", "/api/day", "/api/status"):
                return self.send(404, "text/plain", b"Not found")
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            with closing(connect(self.db_path)) as con:
                body = self.answer(con, url.path, q)
            self.send(200, "application/json", json.dumps(body, separators=(",", ":")).encode())
        except (KeyError, ValueError):
            self.send(400, "text/plain", b"Bad request")

    def answer(self, con, path, q):
        if path == "/api/status":
            first, last = con.execute("SELECT min(ts), max(ts) FROM readings").fetchone()
            try:
                age = round(time.time() - self.log_path.stat().st_mtime)
            except OSError:
                age = None
            return {"first": first, "last": last, "log_age_s": age}
        if q["source"] not in COLUMNS:
            raise ValueError
        if path == "/api/day":
            return day_readings(con, q["source"], date.fromisoformat(q["date"]))
        first, last = date.fromisoformat(q["from"]), date.fromisoformat(q["to"])
        if not 0 <= (last - first).days <= 3660:
            raise ValueError
        return report(con, q["source"], first, last, float(q["high"]), float(q["low"]))

    def send(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def keep_importing(log, db):
    seen = None
    while True:
        try:
            stamp = log.stat().st_mtime_ns
            if stamp != seen:
                with closing(connect(db)) as con:
                    added = import_log(con, log)
                if seen is None:
                    print(f"Imported {added} new rows from {log}", flush=True)
                seen = stamp
        except (OSError, sqlite3.Error) as e:
            print(f"Import failed, will retry: {e}", flush=True)
        time.sleep(IMPORT_EVERY)


def main():
    log, db, host, port = settings()
    Handler.log_path, Handler.db_path = log, db
    threading.Thread(target=keep_importing, args=(log, db), daemon=True).start()
    print(f"Voltage report on http://{host}:{port}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
