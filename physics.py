"""Rocket trajectory physics: 2D flight around a round, non-rotating Earth.

Models inverse-square gravity, an exponential atmosphere with drag,
multi-stage rockets that burn fuel (mass drops as they burn), and a
gravity-turn launch: go straight up, tip over by a small "pitch kick",
then let the rocket's nose follow its velocity.
"""
import math
from dataclasses import dataclass, field

MU = 3.986004418e14      # Earth's gravitational parameter, m^3/s^2
R_EARTH = 6_371_000.0    # m
G0 = 9.80665             # m/s^2
RHO0 = 1.225             # sea-level air density, kg/m^3
H_SCALE = 8_500.0        # atmosphere scale height, m
ATMO_TOP = 140_000.0     # above this, drag is ignored
SPIN_BOOST = 408.0       # eastward speed from Earth's spin at ~28.5° latitude, m/s


@dataclass
class Stage:
    name: str
    dry_t: float      # empty mass, tonnes
    fuel_t: float     # propellant mass, tonnes
    thrust_kn: float  # kN
    isp_s: float      # specific impulse, seconds


@dataclass
class Rocket:
    stages: list
    payload_t: float = 1.0
    diameter_m: float = 3.7
    cd: float = 0.3


@dataclass
class Launch:
    guidance: str = "program"    # "program" (pitch schedule) or "gravity" (kick then follow airflow)
    turn_start_km: float = 1.0   # program: start leaning over at this altitude
    turn_end_km: float = 100.0    # program: finish the lean-over here
    end_pitch_deg: float = 80.0  # program: lean (degrees from vertical) at turn_end
    turn_shape: float = 1.0      # program: <1 leans early, >1 leans late
    target_orbit_km: float = 200.0  # cut engines when the low point of the orbit reaches this (0 = burn everything)
    turn_speed: float = 60.0     # gravity: speed at which the pitch kick happens
    kick_deg: float = 2.0        # gravity: how far the nose tips over at the kick
    spin_boost: bool = True      # launch east and borrow Earth's rotation
    coast_hours: float = 3.0     # how long to keep simulating after burnout


@dataclass
class Result:
    t: list = field(default_factory=list)
    x: list = field(default_factory=list)       # m, Earth-centred
    y: list = field(default_factory=list)
    alt: list = field(default_factory=list)     # m above surface
    speed: list = field(default_factory=list)   # m/s
    accel_g: list = field(default_factory=list)
    q: list = field(default_factory=list)       # dynamic pressure, Pa
    downrange: list = field(default_factory=list)  # m along the surface
    stage: list = field(default_factory=list)   # stage index firing, -1 coasting
    events: list = field(default_factory=list)  # (time, text)
    outcome: str = ""
    apoapsis: float = float("nan")
    periapsis: float = float("nan")
    max_q: float = 0.0
    max_q_t: float = 0.0
    max_g: float = 0.0
    burnout_t: float = 0.0
    burnout_speed: float = 0.0
    delta_v: float = 0.0


def rocket_delta_v(rocket: Rocket) -> float:
    """Ideal (vacuum, no gravity) delta-v from the rocket equation, m/s."""
    total = 0.0
    upper = rocket.payload_t
    for st in reversed(rocket.stages):
        m0 = upper + st.dry_t + st.fuel_t
        m1 = upper + st.dry_t
        if m1 > 0 and m0 > m1:
            total += st.isp_s * G0 * math.log(m0 / m1)
        upper = m0
    return total


def orbit_apsides(x, y, vx, vy):
    """Apoapsis/periapsis altitudes (m) of the orbit through this state.
    Apoapsis is inf for an escape trajectory."""
    r = math.hypot(x, y)
    v2 = vx * vx + vy * vy
    energy = v2 / 2 - MU / r
    h = x * vy - y * vx
    e = math.sqrt(max(0.0, 1 + 2 * energy * h * h / (MU * MU)))
    if energy >= 0:
        rp = h * h / (MU * (1 + e))
        return float("inf"), rp - R_EARTH
    a = -MU / (2 * energy)
    return a * (1 + e) - R_EARTH, a * (1 - e) - R_EARTH


def simulate(rocket: Rocket, launch: Launch) -> Result:
    res = Result()
    res.delta_v = rocket_delta_v(rocket)
    area = math.pi * (rocket.diameter_m / 2) ** 2

    # state: position on top of Earth (0, R), moving east = +x
    x, y = 0.0, R_EARTH
    vx = SPIN_BOOST if launch.spin_boost else 0.0
    vy = 0.0
    # the air moves with the ground; drag uses speed relative to the air
    air_omega = (SPIN_BOOST / R_EARTH) if launch.spin_boost else 0.0

    fuel = [s.fuel_t * 1000 for s in rocket.stages]
    stage_i = 0
    kicked = False
    t = 0.0
    t_end_burn = None
    t_limit = 6 * 3600
    last_rec = -1e9

    def mass():
        m = rocket.payload_t * 1000
        for j in range(stage_i, len(rocket.stages)):
            m += rocket.stages[j].dry_t * 1000 + fuel[j]
        return m

    def accel(px, py, pvx, pvy, thrusting, kick_dir):
        r = math.hypot(px, py)
        alt = r - R_EARTH
        ax = -MU * px / r ** 3
        ay = -MU * py / r ** 3
        m = mass()
        q = 0.0
        if alt < ATMO_TOP:
            rho = RHO0 * math.exp(-max(alt, 0) / H_SCALE)
            # air velocity at this point (rotating with Earth)
            avx, avy = air_omega * py, -air_omega * px
            rvx, rvy = pvx - avx, pvy - avy
            vrel = math.hypot(rvx, rvy)
            q = 0.5 * rho * vrel * vrel
            if vrel > 0:
                d = q * rocket.cd * area / m
                ax -= d * rvx / vrel
                ay -= d * rvy / vrel
        thrust_a = 0.0
        if thrusting:
            st = rocket.stages[stage_i]
            thrust_a = st.thrust_kn * 1000 / m
            dx, dy = kick_dir(px, py, pvx, pvy)
            ax += thrust_a * dx
            ay += thrust_a * dy
        return ax, ay, q, thrust_a

    def direction(px, py, pvx, pvy):
        r = math.hypot(px, py)
        ux, uy = px / r, py / r            # local "up"
        ex, ey = uy, -ux                   # local "east" (downrange)
        alt = r - R_EARTH
        if launch.guidance == "program":
            h0, h1 = launch.turn_start_km * 1000, max(launch.turn_end_km * 1000, launch.turn_start_km * 1000 + 1)
            if alt < h0:
                return ux, uy
            if alt < h1:
                p = math.radians(launch.end_pitch_deg) * ((alt - h0) / (h1 - h0)) ** launch.turn_shape
                return math.cos(p) * ux + math.sin(p) * ex, math.cos(p) * uy + math.sin(p) * ey
            # above the turn: level-off autopilot. Tilt up just enough to stop
            # climbing/falling (over ~60 s) and put the rest into sideways speed.
            vrad = pvx * ux + pvy * uy
            vh = pvx * ex + pvy * ey
            g_eff = MU / r ** 2 - vh * vh / r
            st = rocket.stages[stage_i] if stage_i < len(rocket.stages) else None
            a_th = st.thrust_kn * 1000 / mass() if st else 1.0
            sphi = max(-0.35, min(0.9, (g_eff - vrad / 60.0) / a_th))
            cphi = math.sqrt(1 - sphi * sphi)
            return sphi * ux + cphi * ex, sphi * uy + cphi * ey
        if not kicked:
            return ux, uy
        # gravity turn: point along velocity relative to the air
        avx, avy = air_omega * py, -air_omega * px
        rvx, rvy = pvx - avx, pvy - avy
        v = math.hypot(rvx, rvy)
        if v < 1:
            return ux, uy
        # never let the nose drop below the horizon while low in the air
        dx, dy = rvx / v, rvy / v
        if dx * ux + dy * uy < 0 and r - R_EARTH < 30_000:
            return ex, ey
        return dx, dy

    def record(q, thrust_a, grav_a=None):
        nonlocal last_rec
        r = math.hypot(x, y)
        res.t.append(t)
        res.x.append(x)
        res.y.append(y)
        res.alt.append(r - R_EARTH)
        res.speed.append(math.hypot(vx, vy))
        res.accel_g.append(thrust_a / G0)
        res.q.append(q)
        res.downrange.append(math.atan2(x, y) * R_EARTH)
        res.stage.append(stage_i if t_end_burn is None else -1)
        last_rec = t

    res.events.append((0.0, "Liftoff"))
    record(0, 0)

    while t < t_limit:
        burning = t_end_burn is None and stage_i < len(rocket.stages)
        if burning:
            dt = 0.05
        else:
            r = math.hypot(x, y)
            alt = r - R_EARTH
            dt = 0.5 if alt < ATMO_TOP else min(10.0, max(1.0, alt / 20_000))

        # pitch kick: rotate velocity direction a little toward downrange
        if burning and not kicked and launch.guidance == "gravity":
            r = math.hypot(x, y)
            ux, uy = x / r, y / r
            vrad = vx * ux + vy * uy
            if vrad >= launch.turn_speed:
                kicked = True
                a = math.radians(launch.kick_deg)
                ex, ey = uy, -ux
                avx, avy = air_omega * y, -air_omega * x
                rv = vrad
                # set the air-relative velocity to point kick_deg off vertical
                vx = avx + rv * (math.cos(a) * ux + math.sin(a) * ex)
                vy = avy + rv * (math.cos(a) * uy + math.sin(a) * ey)
                res.events.append((t, f"Pitch kick {launch.kick_deg:g}°"))

        # RK4 on position/velocity, thrust direction re-evaluated in each sub-step
        def deriv(px, py, pvx, pvy):
            ax, ay, q, ta = accel(px, py, pvx, pvy, burning, direction)
            return pvx, pvy, ax, ay, q, ta

        k1 = deriv(x, y, vx, vy)
        k2 = deriv(x + k1[0] * dt / 2, y + k1[1] * dt / 2, vx + k1[2] * dt / 2, vy + k1[3] * dt / 2)
        k3 = deriv(x + k2[0] * dt / 2, y + k2[1] * dt / 2, vx + k2[2] * dt / 2, vy + k2[3] * dt / 2)
        k4 = deriv(x + k3[0] * dt, y + k3[1] * dt, vx + k3[2] * dt, vy + k3[3] * dt)
        x += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        y += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        vx += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
        vy += dt / 6 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3])
        t += dt
        q, thrust_a = k1[4], k1[5]

        if q > res.max_q:
            res.max_q, res.max_q_t = q, t
        if thrust_a / G0 > res.max_g:
            res.max_g = thrust_a / G0

        if burning:
            st = rocket.stages[stage_i]
            fuel[stage_i] -= st.thrust_kn * 1000 / (st.isp_s * G0) * dt
            cutoff = False
            if launch.target_orbit_km > 0 and stage_i > 0 or (launch.target_orbit_km > 0 and len(rocket.stages) == 1):
                apo, peri = orbit_apsides(x, y, vx, vy)
                if peri >= launch.target_orbit_km * 1000:
                    cutoff = True
            if cutoff:
                res.events.append((t, f"Engine cutoff: orbit reached ({st.name} has {fuel[stage_i]/1000:.1f} t fuel left)"))
                stage_i = len(rocket.stages)
                t_end_burn = t
                res.burnout_t = t
                res.burnout_speed = math.hypot(vx, vy)
                res.apoapsis, res.periapsis = orbit_apsides(x, y, vx, vy)
                t_limit = t + launch.coast_hours * 3600
            elif fuel[stage_i] <= 0:
                fuel[stage_i] = 0
                res.events.append((t, f"{st.name} burnout"))
                stage_i += 1
                if stage_i < len(rocket.stages):
                    res.events.append((t, f"{rocket.stages[stage_i].name} ignition"))
                else:
                    t_end_burn = t
                    res.burnout_t = t
                    res.burnout_speed = math.hypot(vx, vy)
                    res.apoapsis, res.periapsis = orbit_apsides(x, y, vx, vy)
                    t_limit = t + launch.coast_hours * 3600

        r = math.hypot(x, y)
        if t - last_rec >= (0.5 if burning else max(dt, 5.0)):
            record(q, thrust_a)

        if r < R_EARTH and t > 1:
            # landed / crashed: put the final point on the surface
            s = R_EARTH / r
            x, y = x * s, y * s
            record(0, 0)
            res.outcome = "crash"
            res.events.append((t, "Hit the ground"))
            break
        if r > 30 * R_EARTH:
            record(q, thrust_a)
            res.outcome = "escape"
            res.events.append((t, "Escaped Earth's gravity"))
            break
    else:
        record(0, 0)

    if t_end_burn is None:
        # still burning when it crashed: report the orbit it was on
        res.apoapsis = max(res.alt)
        res.periapsis = float("nan")
    if not res.outcome:
        res.outcome = "orbit" if res.periapsis > ATMO_TOP else "suborbital"
    return res


PRESETS = {
    "Sounding rocket (suborbital hop)": (
        Rocket([Stage("Stage 1", 0.35, 1.6, 38, 245)], payload_t=0.1, diameter_m=0.45, cd=0.35),
        Launch(guidance="gravity", turn_speed=30, kick_deg=2, spin_boost=False, target_orbit_km=0, coast_hours=0.5),
    ),
    "Two-stage orbital launcher": (
        Rocket([Stage("Stage 1", 25, 395, 7600, 300), Stage("Stage 2", 4, 92, 934, 348)],
               payload_t=10, diameter_m=3.7, cd=0.3),
        Launch(spin_boost=True, coast_hours=3),
    ),
    "Three-stage Moon rocket": (
        Rocket([Stage("Stage 1", 135, 2150, 35100, 280),
                Stage("Stage 2", 40, 450, 5100, 420),
                Stage("Stage 3", 13, 110, 1000, 421)],
               payload_t=45, diameter_m=10.1, cd=0.3),
        Launch(spin_boost=True, target_orbit_km=0, coast_hours=3),
    ),
    "Small orbital rocket": (
        Rocket([Stage("Stage 1", 0.95, 9.25, 192, 311), Stage("Stage 2", 0.25, 2.05, 26, 343)],
               payload_t=0.2, diameter_m=1.2, cd=0.3),
        Launch(spin_boost=True, target_orbit_km=180, coast_hours=3),
    ),
}
