# Synology Mains Voltage

Reads mains voltage logged by a CyberPower UPS to a Synology drive, stores it in a table,
and reports on overvoltage in east London.

- **Source log:** path in `config.local.json` (copy `config.example.json`). Read only: never edit or move it.
  Columns: `timestamp,status,input_v,output_v,battery_pct,load_pct,runtime_s`, about one row a minute.
  Mains voltage is `input_v`. `status` is the UPS state (`OL` = on mains).
- **Unreachable rows:** `status` is `UNREACHABLE` and the other columns are empty when the NAS cannot reach the UPS.
  Never count these as 0 V or as power cuts; report them as missing time.
- **Resolution:** the UPS reports in steps of about 3-4 V (238, 242, 245, 249, 252), so small changes are not visible.
- **Log rotation:** at about 5 MB the logger renames the log to `ups_log.csv.1`, replacing any earlier `.1`.
  Import regularly so no history is lost.
- **UK limits:** 230 V +10% / -6%, so 216.2 V to 253.0 V. Overvoltage means above 253.0 V.
- **Folders:** `app/` server and page, `tests/`, `scripts/check_access.py` (log check), `data/voltage.db` the table.
- **Run:** `reports` in `.claude/launch.json`, or `python app/server.py`, then http://localhost:8765.
- **Test:** `python -m unittest discover -s tests`
- **Colour levels:** only 216.2 V and 253 V are legal limits. 220, 224, 246 and 250 V are suggestions, changeable on the page.
- **Events:** a jump is 7 V or more between readings; a gap is over 10 minutes without a voltage.
- **Clock change:** in the repeated hour each October, rows with the same second are kept once.
- **The GitHub repo is public.** Readings, `config.local.json` and `.env` are git-ignored.
  Ask the owner before publishing any of them.
- **Synology:** changes there are production changes. Show the owner the exact steps and wait for an OK.
- **Status (14 Dec 2026):** live on the Synology: Container Manager project `mains-voltage`, folder `docker/mains-voltage`, port 8765.
  To update it, copy `app/` there and rebuild the project.
- **Folder permission:** the account in `APP_UID` needs its own write permission on the `data` folder.
  Without it the page opens but shows no readings. A folder made from Windows doesn't get this by itself.
