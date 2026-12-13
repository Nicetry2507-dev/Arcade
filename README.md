# Rocket Trajectory Simulator

Design a rocket (up to 3 stages), choose a flight plan, and launch. The simulator
flies it with inverse-square gravity, an exponential atmosphere with drag,
fuel burn (the rocket gets lighter), staging, and Earth's spin.

Run from source: `pip install -r requirements.txt` then `python app.py`.
Build the exe yourself on Windows: `pip install pyinstaller` then
`pyinstaller --onefile --windowed --name RocketSim app.py`.
