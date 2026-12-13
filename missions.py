"""Real flights flown by the rockets in this simulator.

Dates, payloads, crews and outcomes are real. The flight itself is re-simulated
with this app's physics, so timings and orbits are close to, not exactly, the real ones.
Captions are tied either to a time in seconds or to a simulated event ("@maxq", "@bsep",
"@sep1", "@orbit", "@cut0", ...).

Crew-loss accidents (Challenger 1986, Columbia 2003) are deliberately not included as replays.
"""
from dataclasses import dataclass, field


@dataclass
class Mission:
    name: str
    rocket: str            # RocketDef.name
    date: str
    payload: str           # what it carried
    payload_t: float       # mass used in the simulation
    target_km: float
    outcome: str           # "success", "partial", "failure"
    summary: str
    captions: list = field(default_factory=list)   # [(time or "@event", text)]
    crew: str = ""
    failure_t: float = None        # vehicle lost at this time
    failure_text: str = ""
    engine_out: list = field(default_factory=list)  # [(t, stage_index, fraction of that stage's thrust lost)]
    booster_loss: tuple = None     # (t, fraction of booster thrust lost)
    no_ignite: int = None          # stage index that fails to light
    cut_peri_km: float = None      # cut engines when the orbit's low point reaches this (Starship test flights: below 0)
    config_note: str = ""
    failure_kind: str = "explode"   # "explode" or "fall" (stops short, no fireball)
    no_separation: bool = False      # stages never separate
    tumble_t: float = None           # vehicle starts tumbling end over end


M = Mission
MISSIONS = [
    # ------------------------------------------------------------------ Falcon 9
    M("CRS-7", "Falcon 9 Block 5", "June 28, 2015", "Dragon cargo capsule for the ISS", 4.0, 210, "failure",
      "A steel strut holding a helium tank inside the second stage broke under acceleration. The tank broke free, "
      "the stage over-pressurised, and the rocket broke apart 2 minutes 19 seconds after liftoff.",
      [(5, "Cargo run to the International Space Station"), ("@maxq", "Max-Q: peak aerodynamic stress"),
       (130, "A strut inside the second stage is about to fail…")],
      failure_t=139, failure_text="Vehicle broke apart at T+2:19", config_note="Flown on Falcon 9 v1.1; shown on the Block 5 model."),
    M("ORBCOMM OG2 (first landing)", "Falcon 9 Block 5", "December 21, 2015", "11 ORBCOMM satellites", 2.2, 300, "success",
      "Falcon 9's return to flight after CRS-7, and the first time an orbital rocket's first stage flew back and landed upright, at Landing Zone 1 in Cape Canaveral.",
      [(5, "Return to flight, and the first attempt to land a booster on land"), ("@sep1", "Stage separation. The booster flips and heads back to Florida"),
       (480, "The first stage touches down at Landing Zone 1: the first orbital-class booster landing"), ("@orbit", "All 11 satellites on their way to orbit")],
      config_note="Flown on Falcon 9 Full Thrust; shown on the Block 5 model."),
    M("Crew Demo-2", "Falcon 9 Block 5", "May 30, 2020", "Crew Dragon Endeavour", 12.5, 210, "success",
      "The first astronauts launched to orbit from the United States since the Shuttle retired in 2011, and the first crew on a commercial spacecraft.",
      [(5, "Bob Behnken and Doug Hurley ride Crew Dragon Endeavour"), ("@maxq", "Max-Q"), ("@cut0", "MECO, then stage separation"),
       ("@orbit", "Crew Dragon reaches orbit; docking with the ISS the next day")], crew="Bob Behnken, Doug Hurley"),
    M("Starlink (typical)", "Falcon 9 Block 5", "2019 – today", "Stack of Starlink satellites", 16.0, 280, "success",
      "Falcon 9's most common job. Hundreds of these launches built the Starlink network, with boosters re-flown more than 20 times.",
      [(5, "A flat-packed stack of Starlink satellites"), ("@sep1", "The booster heads for a drone ship landing"), ("@orbit", "Satellites released")]),
    # ------------------------------------------------------------------ Falcon Heavy
    M("Falcon Heavy Demo", "Falcon Heavy", "February 6, 2018", "Elon Musk's Tesla Roadster with 'Starman'", 1.3, 200, "success",
      "Falcon Heavy's first flight. The two side boosters landed side by side at Cape Canaveral; the center core missed its drone ship. "
      "The second stage later sent the Roadster into an orbit around the Sun that crosses Mars's orbit.",
      [(5, "Payload: a red Tesla Roadster with a spacesuited mannequin"), ("@bsep", "Side boosters separate. They will land side by side"),
       ("@orbit", "Parking orbit; a final burn hours later sends the Roadster around the Sun")]),
    M("Europa Clipper", "Falcon Heavy", "October 14, 2024", "NASA's Europa Clipper", 6.0, 200, "success",
      "Launched NASA's largest planetary spacecraft toward Jupiter's moon Europa. All three cores were expended to give it enough speed.",
      [(5, "NASA's biggest planetary probe, bound for Jupiter's moon Europa"), ("@bsep", "Side boosters separate"), ("@orbit", "On its way out of Earth's orbit")]),
    # ------------------------------------------------------------------ Starship
    M("Starship Flight 1", "Starship", "April 20, 2023", "No payload (test flight)", 0, 200, "failure",
      "The first full Starship launch. Several Raptor engines failed during ascent, the stages never separated, the stack tumbled, "
      "and the flight termination system destroyed it about four minutes after liftoff at roughly 39 km altitude.",
      [(5, "First integrated flight test. Several Raptors are already out"), (60, "More engines are failing one by one…"),
       (140, "Stage separation should happen now, but it doesn't"), (175, "The stack is tumbling end over end")],
      failure_t=239, failure_text="Flight termination at T+3:59", engine_out=[(0, 0, 0.18), (27, 0, 0.06), (62, 0, 0.06), (85, 0, 0.08), (110, 0, 0.08)],
      no_separation=True, tumble_t=140, cut_peri_km=-50),
    M("Starship Flight 2", "Starship", "November 18, 2023", "No payload (test flight)", 0, 200, "failure",
      "The first 'hot staging': the ship lit its engines while still attached to the booster. Separation worked; the booster was later lost on its way back, "
      "and the ship was lost about eight minutes in, close to the end of its burn, after reaching space.",
      [(5, "Second test: all 33 booster engines stay lit"), ("@sep1", "Hot staging works!"), (400, "The ship is in space, almost at engine cutoff…")],
      failure_t=480, failure_text="Ship lost at about T+8:00", cut_peri_km=-50),
    M("Starship Flight 4", "Starship", "June 6, 2024", "No payload (test flight)", 0, 200, "success",
      "The first fully successful flight: both stages came back through the atmosphere and made soft splashdowns, the booster in the Gulf of Mexico and the ship in the Indian Ocean.",
      [(5, "Goal: bring both stages back"), ("@sep1", "Hot staging; the booster turns back for a soft splashdown"),
       ("@orbit", "The ship coasts halfway around the world to a splashdown in the Indian Ocean")], cut_peri_km=-50),
    M("Starship Flight 5", "Starship", "October 13, 2024", "No payload (test flight)", 0, 200, "success",
      "The Super Heavy booster flew back to the launch tower and was caught out of the air by its 'chopstick' arms: a first in spaceflight.",
      [(5, "Goal: catch the booster with the launch tower"), ("@sep1", "The booster flips and boosts back toward Starbase"),
       (420, "The tower's chopsticks catch the 70-metre booster"), ("@orbit", "The ship heads for the Indian Ocean")], cut_peri_km=-50),
    M("Starship Flight 7", "Starship", "January 16, 2025", "10 Starlink simulators", 2.0, 200, "partial",
      "First flight of the upgraded Block 2 ship. The booster was caught by the tower again, but a fire in the ship's engine bay "
      "led to its loss about eight and a half minutes after launch.",
      [(5, "Debut of the Block 2 ship"), ("@sep1", "Separation; the booster heads home for a second tower catch"),
       (420, "The booster is caught. Meanwhile a fire starts in the ship's engine bay"),],
      failure_t=510, failure_text="Ship lost at about T+8:30", cut_peri_km=-50),
    M("Starship Flight 10", "Starship", "August 26, 2025", "8 Starlink simulators", 2.0, 200, "success",
      "After three ship losses in a row, a near-perfect flight: the ship deployed its dummy satellites, relit a Raptor in space, and splashed down on target in the Indian Ocean.",
      [(5, "A comeback flight after three lost ships"), ("@sep1", "Hot staging"), ("@orbit", "Dummy Starlink satellites deploy from the payload door")], cut_peri_km=-50),
    M("Starship Flight 12 (V3 debut)", "Starship", "May 22, 2026", "No payload (test flight)", 0, 200, "partial",
      "First flight of the bigger Starship V3 from a new launch pad. It lost Raptor engines on the way up but still reached space, "
      "and the ship made its splashdown in the Indian Ocean. The booster had an anomaly during its flyback.",
      [(5, "First launch of Starship Version 3"), (70, "Some Raptor engines shut down, and the rest burn longer to make up"),
       ("@orbit", "Ship in space, bound for an Indian Ocean splashdown")], engine_out=[(70, 0, 0.06)], cut_peri_km=-50,
      config_note="V3 hardware flown; shown on this app's Starship model."),
    # ------------------------------------------------------------------ Saturn V
    M("Apollo 8", "Saturn V", "December 21, 1968", "Apollo command & service module", 29, 185, "success",
      "The first crewed Saturn V, and the first people to leave Earth's orbit and fly around the Moon.",
      [(5, "Frank Borman, Jim Lovell and Bill Anders"), ("@sep1", "S-IC separation"), ("@sep2", "S-IVB ignition"),
       ("@orbit", "Parking orbit; later the S-IVB relights to head for the Moon")], crew="Frank Borman, Jim Lovell, Bill Anders"),
    M("Apollo 11", "Saturn V", "July 16, 1969", "Command module Columbia + lunar module Eagle", 45, 185, "success",
      "The flight that took the first people to walk on the Moon.",
      [(5, "Neil Armstrong, Buzz Aldrin and Michael Collins"), ("@maxq", "Max-Q"), ("@sep1", "First stage spent: five F-1s shut down"),
       ("@sep2", "Third stage ignition"), ("@orbit", "Earth parking orbit; translunar injection comes about 2½ hours later")],
      crew="Neil Armstrong, Buzz Aldrin, Michael Collins"),
    M("Apollo 13", "Saturn V", "April 11, 1970", "Command module Odyssey + lunar module Aquarius", 45, 185, "partial",
      "The launch had its own drama: violent pogo vibration made the second stage's centre J-2 engine shut down over two minutes early. "
      "The other engines burned longer to make up for it and the mission reached orbit. (The famous oxygen-tank explosion came two days later.)",
      [(5, "Jim Lovell, Jack Swigert and Fred Haise"), (330, "Pogo! The S-II centre engine shuts down early"),
       (360, "The four remaining J-2s burn longer to compensate"), ("@orbit", "Orbit reached despite the engine loss")],
      crew="Jim Lovell, Jack Swigert, Fred Haise", engine_out=[(330, 1, 0.2)]),
    # ------------------------------------------------------------------ SLS
    M("Artemis I", "SLS Block 1", "November 16, 2022", "Orion (uncrewed)", 26.5, 185, "success",
      "The first SLS launch sent an uncrewed Orion around the Moon and back on a 25-day test flight.",
      [(5, "First launch of NASA's Space Launch System"), ("@bsep", "The twin solid boosters burn out and separate"),
       ("@sep1", "Core stage separation"), ("@orbit", "Orion and the ICPS reach orbit; next stop, the Moon")]),
    M("Artemis II", "SLS Block 1", "April 1, 2026", "Orion 'Integrity' with four astronauts", 26.5, 185, "success",
      "The first people sent toward the Moon since Apollo 17 in 1972, on a ten-day flight around the Moon and back.",
      [(5, "Reid Wiseman, Victor Glover, Christina Koch and Jeremy Hansen"), ("@bsep", "Boosters clear; the core stage carries on"),
       ("@sep1", "Core stage separation, ICPS ignition"), ("@orbit", "Orion in orbit, ready for its trip around the Moon")],
      crew="Reid Wiseman, Victor Glover, Christina Koch, Jeremy Hansen (CSA)"),
    # ------------------------------------------------------------------ Shuttle
    M("STS-1", "Space Shuttle", "April 12, 1981", "Columbia's first flight", 5, 240, "success",
      "The first Space Shuttle flight, and the first time a new spacecraft carried people on its very first launch.",
      [(5, "John Young and Robert Crippen aboard Columbia"), ("@bsep", "Solid booster separation"), ("@cut0", "Main engine cutoff, then the tank drops away")],
      crew="John Young, Robert Crippen"),
    M("STS-31 (Hubble)", "Space Shuttle", "April 24, 1990", "Hubble Space Telescope", 11.1, 330, "success",
      "Discovery carried the Hubble Space Telescope to an unusually high orbit, around 600 km, and released it the next day.",
      [(5, "Discovery carries the Hubble Space Telescope"), ("@bsep", "Booster separation"), ("@orbit", "In orbit; burns with the Shuttle's own OMS engines will raise it to about 600 km for Hubble")],
      crew="Loren Shriver, Charles Bolden, Steven Hawley, Bruce McCandless, Kathryn Sullivan"),
    M("STS-135", "Space Shuttle", "July 8, 2011", "Supplies for the ISS", 12.9, 230, "success",
      "The 135th and final Space Shuttle mission, flown by Atlantis.",
      [(5, "Atlantis: the last Shuttle launch"), ("@bsep", "Booster separation"), ("@cut0", "Final main engine cutoff of the Shuttle era")],
      crew="Chris Ferguson, Doug Hurley, Sandra Magnus, Rex Walheim"),
    # ------------------------------------------------------------------ Electron
    M("Electron 'It's a Test'", "Electron", "May 25, 2017", "No payload (test flight)", 0.15, 300, "failure",
      "Electron's first flight reached space, but a contractor's ground equipment lost the telemetry link, so range safety terminated the flight. The rocket itself had been working.",
      [(5, "Rocket Lab's first launch, from New Zealand"), ("@sep1", "Second stage running, and in space"), (220, "Ground telemetry lost: range safety must act")],
      failure_t=240, failure_text="Flight terminated by range safety"),
    M("Electron 'Still Testing'", "Electron", "January 21, 2018", "3 small satellites + Humanity Star", 0.15, 300, "success",
      "Electron's first trip to orbit. It also carried the 'Humanity Star', a mirrored disco-ball satellite.",
      [(5, "Second test flight"), ("@orbit", "Orbit! Electron's first success")]),
    # ------------------------------------------------------------------ Atlas V
    M("New Horizons", "Atlas V 551", "January 19, 2006", "New Horizons probe to Pluto", 1.5, 200, "success",
      "Launched the probe that flew past Pluto in 2015. With an extra solid kick stage it left Earth faster than any spacecraft before it.",
      [(5, "Destination: Pluto"), ("@bsep", "Five solid boosters separate"), ("@orbit", "Parking orbit; Centaur and a solid kick stage then fling it out of the solar system")],
      config_note="The real flight added a Star 48B third stage."),
    M("Juno", "Atlas V 551", "August 5, 2011", "Juno Jupiter orbiter", 3.6, 200, "success",
      "Launched NASA's solar-powered Juno spacecraft to Jupiter, where it arrived in 2016.",
      [(5, "Bound for Jupiter"), ("@bsep", "Solid boosters separate"), ("@orbit", "Parking orbit before the escape burn")]),
    # ------------------------------------------------------------------ Delta IV Heavy
    M("Orion EFT-1", "Delta IV Heavy", "December 5, 2014", "Orion test capsule", 21, 200, "success",
      "The first flight of the Orion spacecraft, an uncrewed two-orbit test before its return through the atmosphere.",
      [(5, "Orion's first trip to space"), ("@bsep", "Side cores separate"), ("@orbit", "Orion in orbit")]),
    M("Parker Solar Probe", "Delta IV Heavy", "August 12, 2018", "Parker Solar Probe", 0.7, 200, "success",
      "Launched the spacecraft that now flies closer to the Sun, and faster, than anything humans have built.",
      [(5, "Destination: the Sun's outer atmosphere"), ("@bsep", "Side cores separate"), ("@orbit", "Parking orbit before the burns toward the Sun")],
      config_note="The real flight added a Star 48BV third stage."),
    M("NROL-70 (final Delta)", "Delta IV Heavy", "April 9, 2024", "Classified spy satellite", 12, 200, "success",
      "The last flight of any Delta rocket, ending a family that began in 1960.",
      [(5, "The final Delta launch"), (2, "Its famous fireball at ignition: hydrogen burning off the engines")]),
    # ------------------------------------------------------------------ Ariane 5
    M("Ariane 5 Flight 501", "Ariane 5 ECA", "June 4, 1996", "Four Cluster science satellites", 4.7, 200, "failure",
      "Ariane 5's first flight. Software reused from Ariane 4 overflowed converting a number that was too big, the guidance system crashed, "
      "and the rocket swung sideways and broke apart about 37 seconds after liftoff.",
      [(5, "Ariane 5's maiden flight"), (30, "The guidance software is about to overflow…"), (36, "The nozzles swing hard over and the rocket veers off course")],
      failure_t=37, failure_text="Self-destruct at T+0:37", config_note="Flown on the original Ariane 5 G; shown on the ECA model."),
    M("James Webb Space Telescope", "Ariane 5 ECA", "December 25, 2021", "James Webb Space Telescope", 6.2, 200, "success",
      "A Christmas Day launch so accurate that Webb saved enough fuel to keep working well beyond its planned ten-year mission.",
      [(5, "The James Webb Space Telescope"), ("@bsep", "Boosters separate"), ("@orbit", "On its month-long trip to the L2 point, 1.5 million km away")]),
    # ------------------------------------------------------------------ Ariane 6
    M("Ariane 6 first flight (VA262)", "Ariane 6 (A64)", "July 9, 2024", "Small satellites and experiments", 1.6, 580, "partial",
      "Ariane 6's debut reached orbit and released its satellites, but the restartable upper stage's auxiliary power unit failed before a final burn.",
      [(5, "Europe's new rocket flies for the first time"), ("@orbit", "Orbit reached; payloads deployed")], config_note="Flown as Ariane 62 (two boosters); shown with four."),
    M("Amazon Leo LE-01 (VA267)", "Ariane 6 (A64)", "February 12, 2026", "32 Amazon Leo internet satellites", 19, 450, "success",
      "The first four-booster Ariane 64, and Ariane 6's first commercial mission.",
      [(5, "First Ariane 64, with four P120C boosters"), ("@bsep", "All four boosters separate"), ("@orbit", "32 Amazon Leo satellites in orbit")]),
    # ------------------------------------------------------------------ Vulcan
    M("Vulcan Cert-1", "Vulcan Centaur", "January 8, 2024", "Peregrine lunar lander", 1.3, 200, "success",
      "Vulcan's first flight worked perfectly. Its payload, the Peregrine Moon lander, later suffered a propellant leak and never reached the Moon.",
      [(5, "First flight of ULA's Vulcan"), ("@orbit", "Peregrine is on its way, but a valve problem will doom it")],
      config_note="Flown with 2 boosters (VC2S); shown with four."),
    M("Vulcan Cert-2", "Vulcan Centaur", "October 4, 2024", "Inert test payload", 1.5, 200, "partial",
      "About 37 seconds in, the nozzle fell off one solid booster. The rocket steered through the lopsided thrust, the BE-4s and Centaur made up the difference, and it still hit its orbit.",
      [(5, "Second certification flight"), (37, "A solid booster's nozzle falls off!"), (60, "The guidance compensates for the uneven thrust"),
       ("@orbit", "Right on target anyway")], booster_loss=(37, 0.18), config_note="Flown with 2 boosters (VC2S); shown with four."),
    # ------------------------------------------------------------------ New Glenn
    M("New Glenn NG-1", "New Glenn", "January 16, 2025", "Blue Ring Pathfinder", 20, 200, "partial",
      "New Glenn reached orbit on its first try. The booster was lost during its descent and did not land on the ship Jacklyn.",
      [(5, "Blue Origin's first orbital launch"), ("@sep1", "Stage separation; the booster heads for the ship"),
       ("@orbit", "Orbit on the first attempt")]),
    M("New Glenn NG-2 (ESCAPADE)", "New Glenn", "November 13, 2025", "NASA's twin ESCAPADE Mars probes", 1.0, 200, "success",
      "Sent NASA's twin ESCAPADE probes on their way to Mars, and the booster made its first landing on the ship Jacklyn in the Atlantic.",
      [(5, "Payload: two small Mars orbiters"), ("@sep1", "The booster relights three BE-4s to head for its ship"),
       (590, "Touchdown on Jacklyn, 375 miles downrange"), ("@orbit", "ESCAPADE released")]),
    # ------------------------------------------------------------------ Soyuz
    M("Soyuz MS-10 (abort)", "Soyuz-2.1b", "October 11, 2018", "Soyuz MS-10 crew capsule", 7.1, 200, "failure",
      "A booster's separation sensor had been bent during assembly. At booster separation one strap-on hit the core stage, the rocket started to break up, "
      "and the escape system pulled the crew capsule away. Both astronauts landed safely.",
      [(5, "Aleksey Ovchinin and Nick Hague, bound for the ISS"), (115, "Booster separation: one booster strikes the core"),
       (119, "Abort! The capsule's escape system fires")],
      crew="Aleksey Ovchinin, Nick Hague (both safe)", failure_t=119, failure_text="Launch abort: crew safe",
      config_note="Flown on Soyuz-FG; shown on the Soyuz-2.1b model."),
    M("Luna 25", "Soyuz-2.1b", "August 10, 2023", "Luna 25 lunar lander (with Fregat stage)", 6, 200, "success",
      "Russia's first Moon mission in 47 years launched perfectly, but the lander crashed on the Moon after an engine burn went wrong ten days later.",
      [(5, "Russia's first lunar mission since 1976"), ("@bsep", "The four boosters peel off in the 'Korolev cross'"), ("@orbit", "On its way to the Moon")]),
    # ------------------------------------------------------------------ Long March 5
    M("Long March 5 Y2", "Long March 5", "July 2, 2017", "Shijian-18 satellite", 7.6, 200, "failure",
      "A turbopump problem in one of the core stage's YF-77 engines cut its thrust, and the rocket couldn't reach orbit. It grounded Long March 5 for over two years.",
      [(5, "Second Long March 5 launch"), (346, "A YF-77 engine loses thrust"), ("@cut0", "The core stage has run short")],
      engine_out=[(346, 0, 0.5)], failure_t=720, failure_text="Failed to reach orbit", failure_kind="fall"),
    M("Tianwen-1", "Long March 5", "July 23, 2020", "Tianwen-1 Mars orbiter and rover", 5, 200, "success",
      "Launched China's first Mars mission. Its rover, Zhurong, landed on Mars in May 2021.",
      [(5, "China's first Mars mission"), ("@bsep", "Four boosters separate"), ("@orbit", "Heading for Mars")]),
    M("Chang'e 5", "Long March 5", "November 23, 2020", "Chang'e 5 lunar sample return", 8.2, 200, "success",
      "Launched the mission that brought 1.7 kg of Moon rock back to Earth, the first lunar samples since 1976.",
      [(5, "Mission: bring back Moon rocks"), ("@orbit", "On its way to the Moon")]),
    # ------------------------------------------------------------------ H3
    M("H3 Test Flight 1", "H3-24", "March 7, 2023", "ALOS-3 Earth observation satellite", 3, 300, "failure",
      "The first stage worked, but the second stage's engine never ignited. With no way to reach orbit, it was destroyed by command over the ocean.",
      [(5, "Japan's new H3 flies for the first time"), ("@sep1", "Stage separation… waiting for second-stage ignition"),
       (500, "No ignition. The destruct command will be sent")],
      no_ignite=1, failure_t=840, failure_text="Destroyed by command at about T+14:00", config_note="Flown as H3-22 (two boosters); shown with four."),
    M("H3 Test Flight 2", "H3-24", "February 17, 2024", "Test satellites and a mass simulator", 3, 300, "success",
      "H3's successful return to flight, eleven months after the first launch was lost.",
      [(5, "Second try"), ("@sep1", "Second-stage ignition: this time it lights"), ("@orbit", "Orbit at last")],
      config_note="Flown as H3-22 (two boosters); shown with four."),
]
