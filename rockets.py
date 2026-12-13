"""Real engines and rockets. Figures are approximate public values, rounded;
good for a simulator, not for mission planning."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Engine:
    key: str
    name: str
    maker: str
    fuel: str          # kerolox, methalox, hydrolox, solid, hypergolic
    thrust_sl: float   # kN at sea level (0 if it can't run at sea level)
    thrust_vac: float  # kN in vacuum
    isp_sl: float      # s
    isp_vac: float     # s
    used_on: str
    note: str = ""


E = {e.key: e for e in [
    Engine("merlin1d", "Merlin 1D", "SpaceX", "kerolox", 845, 914, 282, 311, "Falcon 9, Falcon Heavy"),
    Engine("mvac", "Merlin Vacuum", "SpaceX", "kerolox", 0, 981, 0, 348, "Falcon 9 / Heavy upper stage", "Huge nozzle, vacuum only"),
    Engine("raptor2", "Raptor 2", "SpaceX", "methalox", 2256, 2450, 327, 350, "Super Heavy, Starship", "Full-flow staged combustion"),
    Engine("rvac", "Raptor Vacuum", "SpaceX", "methalox", 0, 2530, 0, 380, "Starship (upper stage)", "Vacuum only"),
    Engine("rs25", "RS-25", "Aerojet Rocketdyne", "hydrolox", 1860, 2279, 366, 452, "Space Shuttle, SLS", "Space Shuttle Main Engine"),
    Engine("f1", "F-1", "Rocketdyne", "kerolox", 6770, 7770, 263, 304, "Saturn V first stage", "Most powerful single-chamber liquid engine flown"),
    Engine("j2", "J-2", "Rocketdyne", "hydrolox", 486, 1033, 200, 421, "Saturn V 2nd & 3rd stages"),
    Engine("rd180", "RD-180", "NPO Energomash", "kerolox", 3830, 4150, 311, 338, "Atlas V", "Two chambers, one turbopump"),
    Engine("rl10c", "RL10C", "Aerojet Rocketdyne", "hydrolox", 0, 106, 0, 453, "Centaur (Atlas V, Vulcan)"),
    Engine("rl10b2", "RL10B-2", "Aerojet Rocketdyne", "hydrolox", 0, 110, 0, 465, "Delta IV, SLS ICPS", "Extendable nozzle"),
    Engine("be4", "BE-4", "Blue Origin", "methalox", 2400, 2650, 310, 340, "New Glenn, Vulcan"),
    Engine("be3u", "BE-3U", "Blue Origin", "hydrolox", 0, 710, 0, 445, "New Glenn upper stage"),
    Engine("rs68a", "RS-68A", "Aerojet Rocketdyne", "hydrolox", 3137, 3560, 362, 412, "Delta IV Heavy", "Largest hydrogen engine flown"),
    Engine("rutherford", "Rutherford", "Rocket Lab", "kerolox", 24.9, 25.8, 311, 343, "Electron first stage", "Electric-pump fed"),
    Engine("rutherford_vac", "Rutherford Vacuum", "Rocket Lab", "kerolox", 0, 25.8, 0, 343, "Electron second stage"),
    Engine("vulcain2", "Vulcain 2", "ArianeGroup", "hydrolox", 960, 1359, 318, 429, "Ariane 5 core"),
    Engine("vulcain21", "Vulcain 2.1", "ArianeGroup", "hydrolox", 970, 1370, 318, 431, "Ariane 6 core"),
    Engine("hm7b", "HM7B", "ArianeGroup", "hydrolox", 0, 65, 0, 446, "Ariane 5 ECA upper stage"),
    Engine("vinci", "Vinci", "ArianeGroup", "hydrolox", 0, 180, 0, 457, "Ariane 6 upper stage", "Restartable"),
    Engine("rd107a", "RD-107A", "NPO Energomash", "kerolox", 839, 1020, 263, 320, "Soyuz boosters", "Four chambers"),
    Engine("rd108a", "RD-108A", "NPO Energomash", "kerolox", 792, 990, 257, 320, "Soyuz core stage"),
    Engine("rd0124", "RD-0124", "KBKhA", "kerolox", 0, 294, 0, 359, "Soyuz-2.1b third stage"),
    Engine("yf77", "YF-77", "AALPT", "hydrolox", 510, 700, 310, 430, "Long March 5 core"),
    Engine("yf100", "YF-100", "AALPT", "kerolox", 1200, 1340, 300, 335, "Long March 5 boosters"),
    Engine("yf75d", "YF-75D", "AALPT", "hydrolox", 0, 88, 0, 442, "Long March 5 upper stage"),
    Engine("le9", "LE-9", "Mitsubishi Heavy Industries", "hydrolox", 1100, 1471, 340, 425, "H3 first stage", "Expander bleed cycle"),
    Engine("le5b3", "LE-5B-3", "Mitsubishi Heavy Industries", "hydrolox", 0, 137, 0, 448, "H3 second stage"),
    Engine("nk33", "NK-33", "Kuznetsov", "kerolox", 1510, 1680, 297, 331, "N1 (as NK-15), Antares 100"),
    # solid boosters (thrust is the average over the burn)
    Engine("srb_shuttle", "Shuttle SRB", "Thiokol", "solid", 10600, 11500, 242, 268, "Space Shuttle", "4-segment; ~500 t propellant each"),
    Engine("srb_sls", "SLS 5-segment SRB", "Northrop Grumman", "solid", 13700, 14800, 245, 269, "SLS", "~630 t propellant each"),
    Engine("aj60a", "AJ-60A", "Aerojet Rocketdyne", "solid", 1530, 1688, 255, 279, "Atlas V boosters"),
    Engine("gem63xl", "GEM 63XL", "Northrop Grumman", "solid", 1850, 2050, 255, 283, "Vulcan boosters"),
    Engine("p241", "P241 (EAP)", "ArianeGroup", "solid", 5060, 5500, 250, 275, "Ariane 5 boosters"),
    Engine("p120c", "P120C", "Avio", "solid", 4200, 4500, 255, 279, "Ariane 6 boosters, Vega-C"),
    Engine("srb3", "SRB-3", "IHI Aerospace", "solid", 1900, 2150, 255, 283, "H3 boosters"),
]}


@dataclass
class StageDef:
    name: str
    engines: list            # [(engine_key, count)]
    prop_t: float
    dry_t: float
    length_m: float
    diameter_m: float
    color: str = "#f2f2f2"
    accent: str = "#1b1b1b"
    throttle_with_boosters: float = 1.0   # core throttles down while boosters burn (Falcon Heavy, Delta IV Heavy)
    layout: str = "auto"     # engine map pattern


@dataclass
class BoosterDef:
    name: str
    engine: str
    engines_each: int
    count: int
    prop_t: float            # each
    dry_t: float             # each
    length_m: float
    diameter_m: float
    color: str = "#f2f2f2"
    accent: str = "#1b1b1b"


@dataclass
class RocketDef:
    name: str
    maker: str
    country: str
    first_flight: str
    stages: list
    payload_t: float
    boosters: BoosterDef = None
    fairing_m: float = 0.0       # nose/fairing length
    fairing_color: str = "#f2f2f2"
    target_km: float = 200.0
    turn_end_km: float = 100.0
    end_pitch: float = 80.0
    turn_shape: float = 1.0
    climb_ms: float = -1.0       # <0: first stage follows its flight path; >=0: hands over climbing at this rate (m/s)
    blurb: str = ""
    shuttle: bool = False


def S(*a, **k):
    return StageDef(*a, **k)


ROCKETS = [
    RocketDef("Falcon 9 Block 5", "SpaceX", "USA", "2018",
              [S("Stage 1", [("merlin1d", 9)], 411, 22.2, 41.2, 3.7, layout="octaweb"),
               S("Stage 2", [("mvac", 1)], 107.5, 4.0, 13.8, 3.7)],
              payload_t=15, fairing_m=13.1, turn_end_km=100, end_pitch=85, turn_shape=0.4, climb_ms=-1,
              blurb="Reusable two-stage workhorse; the first stage lands and flies again."),
    RocketDef("Falcon Heavy", "SpaceX", "USA", "2018",
              [S("Center core", [("merlin1d", 9)], 411, 25, 41.2, 3.7, throttle_with_boosters=0.62, layout="octaweb"),
               S("Stage 2", [("mvac", 1)], 107.5, 4.0, 13.8, 3.7)],
              payload_t=30, fairing_m=13.1,
              boosters=BoosterDef("Side booster", "merlin1d", 9, 2, 411, 22.2, 41.2, 3.7),
              blurb="Three Falcon 9 cores strapped together: 27 Merlin engines at liftoff."),
    RocketDef("Starship", "SpaceX", "USA", "2023",
              [S("Super Heavy", [("raptor2", 33)], 3400, 200, 71, 9.0, color="#c9ccd1", accent="#8d939b", layout="starship33"),
               S("Starship", [("raptor2", 3), ("rvac", 3)], 1500, 130, 52, 9.0, color="#c9ccd1", accent="#2a2a2a", layout="ship6")],
              payload_t=100, target_km=230, turn_end_km=110,
              blurb="The largest and most powerful rocket ever flown; both stages are designed to be fully reusable."),
    RocketDef("Saturn V", "NASA", "USA", "1967",
              [S("S-IC", [("f1", 5)], 2077, 131, 42, 10.1, accent="#151515", layout="cross5"),
               S("S-II", [("j2", 5)], 444, 36, 24.9, 10.1, accent="#151515", layout="cross5"),
               S("S-IVB", [("j2", 1)], 109, 13, 17.8, 6.6, accent="#151515")],
              payload_t=45, fairing_m=25, target_km=185,
              turn_end_km=100, end_pitch=90, turn_shape=0.4, climb_ms=-1,
              blurb="Apollo's Moon rocket. The S-IVB parks in orbit, then relights to send the crew to the Moon."),
    RocketDef("SLS Block 1", "NASA", "USA", "2022",
              [S("Core stage", [("rs25", 4)], 987, 85, 65, 8.4, color="#d77a2e", accent="#b55f1c", layout="square4"),
               S("ICPS", [("rl10b2", 1)], 26.9, 3.5, 13.7, 5.0)],
              payload_t=26.5, fairing_m=20, target_km=185, 
              boosters=BoosterDef("Solid booster", "srb_sls", 1, 2, 631, 99, 54, 3.7, color="#f2f2f2"),
              turn_end_km=130, end_pitch=70, turn_shape=1.0, climb_ms=900,
              blurb="Artemis Moon rocket: four Shuttle engines and two five-segment solid boosters."),
    RocketDef("Space Shuttle", "NASA", "USA", "1981",
              [S("Orbiter + External Tank", [("rs25", 3)], 730, 104.5, 47, 8.4, color="#c86a25", accent="#a85618", layout="triangle3")],
              payload_t=24, target_km=200, turn_end_km=115,
              boosters=BoosterDef("Solid booster", "srb_shuttle", 1, 2, 500, 91, 45, 3.7),
              blurb="Winged orbiter on a giant fuel tank with two solid boosters. Flew 135 missions.", shuttle=True),
    RocketDef("Electron", "Rocket Lab", "New Zealand / USA", "2017",
              [S("Stage 1", [("rutherford", 9)], 9.25, 0.95, 12.1, 1.2, color="#1c1c1c", accent="#3a3a3a", layout="octaweb"),
               S("Stage 2", [("rutherford_vac", 1)], 2.05, 0.25, 2.4, 1.2, color="#1c1c1c", accent="#3a3a3a")],
              payload_t=0.2, fairing_m=2.5, fairing_color="#1c1c1c", target_km=180,
              blurb="Small carbon-fibre launcher whose engines use battery-powered electric pumps."),
    RocketDef("Atlas V 551", "ULA", "USA", "2002",
              [S("Common Core", [("rd180", 1)], 284, 21, 32.5, 3.8, color="#e9e3d6", accent="#c98f3f"),
               S("Centaur", [("rl10c", 1)], 20.8, 2.2, 12.7, 3.05)],
              payload_t=18.8, fairing_m=20.7,
              boosters=BoosterDef("Solid booster", "aj60a", 1, 5, 42.6, 4.4, 20, 1.6),
              turn_end_km=100, end_pitch=85, turn_shape=0.6, climb_ms=700,
              blurb="Russian RD-180 engine plus up to five solid boosters; launched New Horizons and Perseverance."),
    RocketDef("Delta IV Heavy", "ULA", "USA", "2004",
              [S("Center core", [("rs68a", 1)], 202, 26, 40.8, 5.1, color="#e27d2b", accent="#c4661c", throttle_with_boosters=0.58),
               S("Upper stage", [("rl10b2", 1)], 27.2, 3.5, 13.7, 5.1)],
              payload_t=28, fairing_m=19.1,
              boosters=BoosterDef("Side core", "rs68a", 1, 2, 202, 26, 40.8, 5.1, color="#e27d2b", accent="#c4661c"),
              turn_end_km=60, end_pitch=60, turn_shape=0.6, climb_ms=-1,
              blurb="Three hydrogen-fuelled cores; famous for setting itself on fire at ignition."),
    RocketDef("Ariane 5 ECA", "ArianeGroup", "Europe", "2002",
              [S("EPC core", [("vulcain2", 1)], 170, 14, 31, 5.4),
               S("ESC-A", [("hm7b", 1)], 14.9, 4.5, 4.7, 5.4)],
              payload_t=20, fairing_m=17,
              boosters=BoosterDef("Solid booster", "p241", 1, 2, 240, 33, 31.6, 3.05),
              turn_end_km=100, end_pitch=85, turn_shape=0.4, climb_ms=1200,
              blurb="Europe's heavy launcher for 27 years; launched the James Webb Space Telescope."),
    RocketDef("Ariane 6 (A64)", "ArianeGroup", "Europe", "2024",
              [S("Core stage", [("vulcain21", 1)], 149, 15, 30, 5.4),
               S("Upper stage", [("vinci", 1)], 31, 5, 11.6, 5.4)],
              payload_t=21.6, fairing_m=20,
              boosters=BoosterDef("Solid booster", "p120c", 1, 4, 142, 11, 13.5, 3.4),
              blurb="Successor to Ariane 5 with a restartable Vinci upper stage."),
    RocketDef("Vulcan Centaur", "ULA", "USA", "2024",
              [S("Booster", [("be4", 2)], 397, 35, 33.3, 5.4, color="#e9e3d6", accent="#2a2a2a"),
               S("Centaur V", [("rl10c", 2)], 54, 5, 11.7, 5.4)],
              payload_t=15, fairing_m=21,
              boosters=BoosterDef("Solid booster", "gem63xl", 1, 4, 48, 5.5, 22, 1.6),
              turn_end_km=100, end_pitch=60, turn_shape=1.0, climb_ms=-1,
              blurb="Atlas V's replacement, powered by two methane-burning BE-4 engines."),
    RocketDef("New Glenn", "Blue Origin", "USA", "2025",
              [S("First stage", [("be4", 7)], 1000, 150, 57.5, 7.0, color="#eef0f3", accent="#1f3b73", layout="hex7"),
               S("Second stage", [("be3u", 2)], 190, 20, 23.4, 7.0)],
              payload_t=45, fairing_m=22,
              turn_end_km=80, end_pitch=85, turn_shape=1.0, climb_ms=-1,
              blurb="Heavy-lift rocket with a reusable first stage that lands on a ship."),
    RocketDef("Soyuz-2.1b", "Roscosmos", "Russia", "2006",
              [S("Core (Block A)", [("rd108a", 1)], 90, 6.5, 27.1, 2.95, color="#9db08e", accent="#6f8162"),
               S("Block I", [("rd0124", 1)], 25.4, 2.4, 6.7, 2.66, color="#9db08e", accent="#6f8162")],
              payload_t=8.2, fairing_m=11.4,
              boosters=BoosterDef("Booster (Block B-G)", "rd107a", 1, 4, 39.6, 3.8, 19.6, 2.68, color="#9db08e", accent="#6f8162"),
              turn_end_km=100, end_pitch=75, turn_shape=1.0, climb_ms=0,
              blurb="Descendant of the R-7 that launched Sputnik; four boosters peel off in the 'Korolev cross'."),
    RocketDef("Long March 5", "CALT", "China", "2016",
              [S("Core stage", [("yf77", 2)], 158, 17, 33, 5.0),
               S("Second stage", [("yf75d", 2)], 23, 3.4, 11.5, 5.0)],
              payload_t=25, fairing_m=20.5,
              boosters=BoosterDef("Liquid booster", "yf100", 2, 4, 142, 12, 27.6, 3.35),
              blurb="China's heavy lifter; launched the Tianwen-1 Mars mission and space station modules."),
    RocketDef("H3-24", "JAXA / Mitsubishi", "Japan", "2023",
              [S("First stage", [("le9", 2)], 222, 20, 37, 5.2),
               S("Second stage", [("le5b3", 1)], 23, 3, 11.8, 5.2)],
              payload_t=10, fairing_m=16,
              boosters=BoosterDef("Solid booster", "srb3", 1, 4, 66.8, 9, 14.6, 2.5),
              blurb="Japan's new flagship rocket, built to cut launch costs in half."),
]
