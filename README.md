# Rocket Trajectory Simulator

Desktop app (Python + tkinter) with four tabs:

- **Launch** - livestream-style mission view of 16 real rockets (Falcon 9, Falcon Heavy, Starship,
  Saturn V, SLS, Space Shuttle, Electron, Atlas V, Delta IV Heavy, Ariane 5 & 6, Vulcan, New Glenn,
  Soyuz, Long March 5, H3): animated plumes, gauges, engine maps, event timeline, engine cam.
- **Flight data** - altitude, speed, g-force and dynamic pressure graphs plus the event log.
- **Model & high power** - real motors from 1/2A to N, ejection delays, parachutes, wind drift.
- **Engines & rockets** - reference tables.

Physics: inverse-square gravity, exponential atmosphere and drag, thrust and Isp that improve as the
air thins, strap-on boosters, staging, Earth's spin, and a pitch-program autopilot.
Figures are approximate public values.

Run from source: `pip install -r requirements.txt` then `python app.py`.
