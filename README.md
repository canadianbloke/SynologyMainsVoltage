# SynologyMainsVoltage

Reads the mains voltage that a CyberPower UPS logs on a Synology drive, keeps it in a table,
and shows it as an interactive web page that highlights high and low voltage against the UK limits
(230 V +10% / -6%, so 216.2 V to 253 V).

## The page
- **A** heatmap by day and hour, **B** daily range, **C** daily change, **D** time in each colour band, **E** typical day.
- Choose dates, input or output voltage, the scale and the colour levels. Click a day for every reading; drag to zoom.
- Lists unusual events: high, low, sudden jumps, missing readings and time on battery.

Python standard library only. The UPS log is never changed.

## Run on a PC
1. Copy `config.example.json` to `config.local.json` and set the path to `ups_log.csv`.
2. Run `python app/server.py` and open http://localhost:8765.

Tests: `python -m unittest discover -s tests`

## Run on a Synology
1. Copy `app/`, `Dockerfile`, `compose.yaml` and `.env.example` to a folder under `docker`, and create an empty `data` folder there.
   Give the account from step 2 write permission on `data`.
2. Rename `.env.example` to `.env` and fill it in.
3. In Container Manager, choose Project > Create and pick that folder.
4. Open `http://<synology address>:8765`.

The page has no sign-in. Keep it on the home network: don't forward port 8765 on the router.
