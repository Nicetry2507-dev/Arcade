"""Model and high-power rocket flight: real motor classes A–N, launch rail,
weathercocking into the wind, drag, ejection delay, parachute descent and drift.
Motor figures are approximate (rounded from typical certification data)."""
import math
from dataclasses import dataclass, field

G0 = 9.80665


@dataclass(frozen=True)
class Motor:
    code: str          # e.g. "C6-5"
    maker: str
    dia_mm: int
    impulse: float     # total impulse, N·s
    burn: float        # s
    peak: float        # N
    kind: str          # "black powder" or "composite"
    delays: tuple      # available ejection delays, s (empty = electronics / plugged)

    @property
    def avg(self):
        return self.impulse / self.burn

    @property
    def cls(self):
        lim = 2.5
        letters = "ABCDEFGHIJKLMNO"
        if self.impulse <= 1.25:
            return "1/2A"
        for L in letters:
            if self.impulse <= lim + 1e-9:
                return L
            lim *= 2
        return "O"

    @property
    def prop_kg(self):
        isp = 80 if self.kind == "black powder" else 190
        return self.impulse / (isp * G0)

    @property
    def mass_kg(self):
        return self.prop_kg * (2.3 if self.kind == "black powder" else (1.9 if self.impulse < 400 else 1.7))

    def thrust(self, t):
        """Approximate thrust curve, scaled so the area equals the total impulse."""
        if t < 0 or t > self.burn:
            return 0.0
        u = t / self.burn
        if self.kind == "black powder":
            # sharp spike, then a long sustain
            spike = self.peak
            sustain = max(0.2, (self.impulse - 0.5 * spike * 0.18 * self.burn) / (0.82 * self.burn))
            if u < 0.08:
                f = spike * u / 0.08
            elif u < 0.18:
                f = spike - (spike - sustain) * (u - 0.08) / 0.10
            elif u < 0.93:
                f = sustain
            else:
                f = sustain * (1 - (u - 0.93) / 0.07)
            return max(0.0, f) * self._k
        # composite: quick rise, gentle hump, tail-off
        if u < 0.05:
            f = u / 0.05
        elif u < 0.88:
            f = 1.0 + 0.12 * math.sin(math.pi * (u - 0.05) / 0.83)
        else:
            f = 1.0 * (1 - (u - 0.88) / 0.12)
        return f * self.avg * self._k

    @property
    def _k(self):
        # normalise numerically once
        key = ("_k", self.code)
        if key not in _K:
            _K[key] = 1.0
            n = 400
            s = sum(self.thrust((i + 0.5) / n * self.burn) for i in range(n)) * self.burn / n
            _K[key] = self.impulse / s if s > 0 else 1.0
        return _K[key]


_K = {}

MOTORS = [
    Motor("1/2A3-4T", "Estes", 13, 1.2, 0.36, 7.6, "black powder", (2, 4)),
    Motor("A10-3T", "Estes", 13, 2.5, 0.26, 13.0, "black powder", (0, 3)),
    Motor("A8-3", "Estes", 18, 2.5, 0.73, 10.7, "black powder", (3, 5)),
    Motor("B4-4", "Estes", 18, 5.0, 1.2, 13.0, "black powder", (2, 4, 6)),
    Motor("B6-4", "Estes", 18, 5.0, 0.86, 12.1, "black powder", (0, 2, 4, 6)),
    Motor("C6-5", "Estes", 18, 10.0, 1.86, 14.1, "black powder", (0, 3, 5, 7)),
    Motor("C11-5", "Estes", 24, 10.0, 0.81, 21.6, "black powder", (0, 3, 5, 7)),
    Motor("D12-5", "Estes", 24, 16.8, 1.65, 29.7, "black powder", (0, 3, 5, 7)),
    Motor("E12-6", "Estes", 24, 30.0, 2.4, 33.0, "black powder", (0, 4, 6, 8)),
    Motor("E30-7T", "AeroTech", 24, 40.0, 1.3, 49.0, "composite", (4, 7)),
    Motor("F15-6", "Estes", 29, 49.6, 3.45, 25.3, "black powder", (0, 4, 6, 8)),
    Motor("F39-6T", "AeroTech", 24, 50.0, 1.3, 59.0, "composite", (6, 9)),
    Motor("G80-7T", "AeroTech", 29, 120.0, 1.5, 100.0, "composite", (4, 7, 10)),
    Motor("G40-7W", "AeroTech", 29, 120.0, 3.0, 64.0, "composite", (4, 7, 10)),
    Motor("H128W", "AeroTech", 29, 176.0, 1.4, 190.0, "composite", (6, 10, 14)),
    Motor("H242T", "AeroTech", 38, 230.0, 1.0, 330.0, "composite", (6, 10, 14)),
    Motor("I284W", "AeroTech", 38, 485.0, 1.7, 380.0, "composite", (6, 10, 14)),
    Motor("I435T", "AeroTech", 38, 600.0, 1.4, 560.0, "composite", (6, 10, 14)),
    Motor("J350W", "AeroTech", 38, 700.0, 2.0, 520.0, "composite", (6, 10, 14)),
    Motor("J570W", "AeroTech", 54, 1000.0, 1.8, 760.0, "composite", (6, 10, 14)),
    Motor("K550W", "AeroTech", 54, 1590.0, 3.0, 800.0, "composite", (6, 10, 14)),
    Motor("K1050W", "AeroTech", 54, 2400.0, 2.3, 1500.0, "composite", (6, 10, 14)),
    Motor("L1150R", "AeroTech", 75, 3500.0, 3.1, 1450.0, "composite", (6, 10, 14)),
    Motor("L850W", "AeroTech", 75, 3700.0, 4.4, 1200.0, "composite", ()),
    Motor("M1297W", "AeroTech", 75, 5200.0, 4.0, 1700.0, "composite", ()),
    Motor("M2500T", "AeroTech", 98, 9000.0, 3.6, 3200.0, "composite", ()),
    Motor("N2000W", "AeroTech", 98, 13000.0, 6.5, 2700.0, "composite", ()),
]
MOTOR_BY_CODE = {m.code: m for m in MOTORS}


def cert_level(m):
    c = m.cls
    if c in ("H", "I"):
        return "High power · Level 1"
    if c in ("J", "K", "L"):
        return "High power · Level 2"
    if c in ("M", "N", "O"):
        return "High power · Level 3"
    if c in ("E", "F", "G"):
        return "Mid power"
    return "Model rocket"


@dataclass
class Kit:
    name: str
    mass_g: float        # without motor
    dia_mm: float
    length_cm: float
    cd: float
    mount_mm: int        # motor mount diameter
    chute_cm: float
    motor: str
    color: str = "#e8473b"
    rail_m: float = 1.0
    drogue_cm: float = 0.0   # high-power dual deploy: drogue at apogee, main at main_alt
    main_alt_m: float = 150.0


KITS = [
    Kit("Mini rocket (13 mm)", 12, 18, 30, 0.7, 13, 25, "A10-3T", "#3fa7f5"),
    Kit("Beginner rocket (18 mm)", 34, 25, 40, 0.75, 18, 30, "B6-4", "#e8473b"),
    Kit("Two-stage-size sport rocket (18 mm)", 45, 25, 60, 0.75, 18, 38, "C6-5", "#f2c230"),
    Kit("Big model rocket (24 mm)", 125, 41, 80, 0.75, 24, 45, "D12-5", "#7d4cdb"),
    Kit("Mid-power rocket (29 mm)", 650, 54, 110, 0.6, 29, 90, "G80-7T", "#2bb673", rail_m=1.8),
    Kit("Level 1 cert rocket (38 mm)", 1500, 75, 150, 0.55, 38, 120, "I284W", "#ff7a1a", rail_m=2.4),
    Kit("Level 2 rocket (54 mm)", 3500, 98, 210, 0.5, 54, 150, "K550W", "#1f6fd1", rail_m=3.0, drogue_cm=45, main_alt_m=200),
    Kit("Level 3 rocket (75 mm)", 9000, 152, 300, 0.5, 75, 240, "M1297W", "#d6d6d6", rail_m=4.5, drogue_cm=75, main_alt_m=250),
    Kit("Big Level 3 rocket (98 mm)", 16000, 203, 380, 0.5, 98, 300, "N2000W", "#222222", rail_m=6.0, drogue_cm=90, main_alt_m=300),
]


@dataclass
class ModelResult:
    t: list = field(default_factory=list)
    x: list = field(default_factory=list)
    y: list = field(default_factory=list)
    v: list = field(default_factory=list)
    a: list = field(default_factory=list)
    thrust: list = field(default_factory=list)
    phase: list = field(default_factory=list)   # boost, coast, drogue, main, landed
    events: list = field(default_factory=list)  # (t, text)
    apogee: float = 0.0
    t_apogee: float = 0.0
    max_v: float = 0.0
    max_mach: float = 0.0
    max_g: float = 0.0
    rail_v: float = 0.0
    burnout_t: float = 0.0
    burnout_alt: float = 0.0
    eject_t: float = 0.0
    eject_alt: float = 0.0
    eject_v: float = 0.0       # vertical speed at ejection (+ up)
    land_v: float = 0.0
    drift: float = 0.0
    flight_t: float = 0.0
    best_delay: float = 0.0
    twr: float = 0.0
    warnings: list = field(default_factory=list)
    liftoff_mass: float = 0.0


def air_density(h):
    return 1.225 * math.exp(-max(h, 0) / 8500)


def sound_speed(h):
    T = max(216.65, 288.15 - 0.0065 * h)
    return math.sqrt(1.4 * 287.05 * T)


def fly(kit: Kit, motor: Motor, delay: float, angle_deg=5.0, rail_m=None, wind=3.0):
    rail_m = kit.rail_m if rail_m is None else rail_m
    """delay < 0 means 'electronics: deploy at apogee'."""
    res = ModelResult()
    dry = kit.mass_g / 1000 + (motor.mass_kg - motor.prop_kg)
    prop0 = motor.prop_kg
    area = math.pi * (kit.dia_mm / 2000) ** 2
    chute_area = math.pi * (kit.chute_cm / 200) ** 2
    drogue_area = math.pi * (kit.drogue_cm / 200) ** 2
    ang = math.radians(angle_deg)
    dirx, diry = math.sin(ang), math.cos(ang)  # leans downwind (+x)
    x = y = vx = vy = 0.0
    t = 0.0
    impulse_used = 0.0
    on_rail = True
    phase = "boost"
    deployed = None          # None, "drogue", "main"
    res.liftoff_mass = dry + prop0
    res.twr = motor.peak / ((dry + prop0) * G0)
    apogee_hit = False
    eject_time = motor.burn + delay if delay >= 0 else None
    last = -1
    while t < 6000:
        f = motor.thrust(t)
        burned = min(1.0, impulse_used / motor.impulse)
        m = dry + prop0 * (1 - burned)
        h = y
        rho = air_density(h)
        # relative wind
        rvx, rvy = vx - wind, vy
        vr = math.hypot(rvx, rvy)
        if deployed is None:
            cda = kit.cd * area
        elif deployed == "drogue":
            cda = 1.5 * drogue_area + kit.cd * area
        else:
            cda = 1.5 * chute_area + kit.cd * area
        drag = 0.5 * rho * vr * vr * cda
        if on_rail:
            ax = (f - drag - m * G0 * diry) / m * dirx
            ay = (f - drag - m * G0 * diry) / m * diry
            if (f - m * G0 * diry) <= 0 and vx == 0 and vy == 0:
                ax = ay = 0.0
        else:
            if deployed is None and vr > 0.5:
                nx, ny = -rvx / vr, -rvy / vr    # nose into the relative wind (weathercocking)
                nx, ny = -nx, -ny
                tx, ty = rvx / vr, rvy / vr
            else:
                tx, ty = dirx, diry
            dt_ = 0.002 if t < motor.burn + 0.2 else (0.01 if deployed is None else (0.1 if y > 300 else 0.02))
            da = drag / m
            if vr > 0 and da * dt_ > 0.9 * vr:   # keep strong parachute drag from overshooting
                da = 0.9 * vr / dt_
            ax = (f * tx - (da * m * rvx / vr if vr > 0 else 0)) / m
            ay = (f * ty - (da * m * rvy / vr if vr > 0 else 0)) / m - G0
        dt = 0.002 if t < motor.burn + 0.2 else (0.01 if deployed is None else (0.1 if y > 300 else 0.02))
        vx += ax * dt
        vy += ay * dt
        x += vx * dt
        y += vy * dt
        impulse_used += f * dt
        t += dt
        sp = math.hypot(vx, vy)
        a_g = math.hypot(ax, ay + (0 if on_rail else G0)) / G0
        if on_rail and (x * x + y * y) ** 0.5 >= rail_m:
            on_rail = False
            res.rail_v = sp
            res.events.append((t, f"Leaves the rail at {sp:.0f} m/s"))
        if on_rail and t >= motor.burn:
            res.events.append((t, "Never left the pad"))
            res.warnings.append("Too heavy for this motor: it never left the launch pad. Use a bigger motor or a lighter rocket.")
            res.t.append(t); res.x.append(0.0); res.y.append(0.0); res.v.append(0.0); res.a.append(0.0)
            res.thrust.append(0.0); res.phase.append("landed")
            res.flight_t = t
            res.burnout_t = t
            return res
        if phase == "boost" and t >= motor.burn:
            phase = "coast"
            res.burnout_t, res.burnout_alt = t, y
            res.events.append((t, "Motor burnout"))
        if not apogee_hit and vy < 0 and not on_rail and t > 0.05:
            apogee_hit = True
            res.apogee, res.t_apogee = y, t
            res.events.append((t, f"Apogee {y:,.0f} m"))
            if delay < 0 and deployed is None:
                deployed = "drogue" if kit.drogue_cm else "main"
                res.eject_t, res.eject_alt, res.eject_v = t, y, vy
                res.events.append((t, "Electronics fire: " + ("drogue out" if kit.drogue_cm else "parachute out")))
                phase = deployed
        if eject_time is not None and deployed is None and t >= eject_time:
            deployed = "drogue" if kit.drogue_cm else "main"
            res.eject_t, res.eject_alt, res.eject_v = t, y, vy
            res.events.append((t, "Ejection charge: " + ("drogue out" if kit.drogue_cm else "parachute out")))
            phase = deployed
        if deployed == "drogue" and y <= kit.main_alt_m and apogee_hit:
            deployed = "main"
            phase = "main"
            res.events.append((t, f"Main parachute at {y:,.0f} m"))
        if not on_rail and y <= 0 and t > 0.5:
            res.land_v = sp
            res.drift = x
            res.flight_t = t
            res.events.append((t, f"Landed {abs(x):,.0f} m away at {sp:.1f} m/s"))
            phase = "landed"
            y = 0
        if sp > res.max_v:
            res.max_v = sp
            res.max_mach = sp / sound_speed(y)
        if a_g > res.max_g and t < motor.burn + 0.1:
            res.max_g = a_g
        if t - last >= (0.01 if t < motor.burn + 1 else (0.1 if t < 400 else 1.0)):
            res.t.append(t)
            res.x.append(x)
            res.y.append(max(0.0, y))
            res.v.append(sp)
            res.a.append(a_g)
            res.thrust.append(f)
            res.phase.append(phase)
            last = t
        if phase == "landed":
            break
    if delay >= 0:
        res.best_delay = fly(kit, motor, -1, angle_deg=angle_deg, rail_m=rail_m, wind=wind).best_delay
    else:
        res.best_delay = max(0.0, res.t_apogee - motor.burn)
    # warnings
    if res.rail_v < 15:
        res.warnings.append(f"Slow off the rail ({res.rail_v:.0f} m/s). Aim for 15+ m/s: use a longer rail or a punchier motor.")
    if res.twr < 5:
        res.warnings.append(f"Low thrust-to-weight ({res.twr:.1f}:1). 5:1 or more is the usual minimum.")
    if motor.dia_mm != kit.mount_mm:
        res.warnings.append(f"This motor is {motor.dia_mm} mm but the rocket takes {kit.mount_mm} mm motors.")
    if delay >= 0 and res.eject_t:
        if res.eject_v > 8:
            res.warnings.append(f"Ejection too early: still climbing at {res.eject_v:.0f} m/s. Ideal delay: {res.best_delay:.0f} s.")
        elif res.eject_v < -25:
            res.warnings.append(f"Ejection late: falling at {abs(res.eject_v):.0f} m/s when the chute comes out. Ideal delay: {res.best_delay:.0f} s.")
    if res.land_v > 7.5:
        res.warnings.append(f"Hard landing ({res.land_v:.1f} m/s). A bigger parachute would help.")
    return res


def best_delay_choice(kit, motor, **kw):
    """Fly once with electronics to find the ideal delay, then pick the closest one the motor offers."""
    r = fly(kit, motor, -1, **kw)
    if not motor.delays:
        return -1, r.best_delay
    return min(motor.delays, key=lambda d: abs(d - r.best_delay)), r.best_delay
