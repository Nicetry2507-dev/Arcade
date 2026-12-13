"""Orbital launch physics: 2D flight around a round Earth.

Inverse-square gravity, exponential atmosphere with drag, engines whose thrust
and efficiency improve as the air thins, strap-on boosters that burn alongside
the core, staging, and a pitch-program autopilot that levels off in space.
"""
import math
from dataclasses import dataclass, field

from rockets import E, RocketDef

MU = 3.986004418e14
R_EARTH = 6_371_000.0
G0 = 9.80665
RHO0 = 1.225
H_SCALE = 8_500.0     # density scale height
P_SCALE = 7_400.0     # pressure scale height (for engine performance)
ATMO_TOP = 140_000.0
SPIN = 408.0          # m/s eastward from Earth's spin at ~28.5° latitude
CD = 0.3
SEP_COAST = 3.0       # seconds between one stage's cutoff and the next one's ignition


def engine_thrust(key, p_ratio):
    """Thrust (N) and mass flow (kg/s) of one engine at a given air pressure (1 = sea level)."""
    e = E[key]
    mdot = e.thrust_vac * 1000 / (e.isp_vac * G0)
    sl = e.thrust_sl if e.thrust_sl > 0 else e.thrust_vac * 0.45   # vacuum nozzles lose a lot at sea level
    f = (e.thrust_vac - (e.thrust_vac - sl) * p_ratio) * 1000
    return f, mdot


@dataclass
class Sample:
    t: float
    x: float
    y: float
    vx: float
    vy: float
    alt: float
    speed: float
    pitch: float      # thrust/nose angle from local vertical, degrees
    q: float
    g: float          # sensed acceleration in g
    stage: int        # stage index firing, -1 = coasting
    boosters: bool    # boosters still attached
    firing: bool
    throttle: float
    p_ratio: float
    downrange: float


@dataclass
class Event:
    t: float
    key: str
    label: str


@dataclass
class Result:
    rocket: RocketDef
    samples: list = field(default_factory=list)
    events: list = field(default_factory=list)
    stage1_track: list = field(default_factory=list)   # (t, alt, speed) of the first stage after it drops away
    outcome: str = ""
    apoapsis: float = float("nan")
    periapsis: float = float("nan")
    max_q: float = 0.0
    max_q_t: float = 0.0
    max_g: float = 0.0
    orbit_t: float = 0.0
    delta_v: float = 0.0
    liftoff_mass_t: float = 0.0
    liftoff_thrust_kn: float = 0.0
    mission: object = None
    lost_t: float = None


def apsides(x, y, vx, vy):
    r = math.hypot(x, y)
    energy = (vx * vx + vy * vy) / 2 - MU / r
    h = x * vy - y * vx
    e = math.sqrt(max(0.0, 1 + 2 * energy * h * h / MU ** 2))
    if energy >= 0:
        return float("inf"), h * h / (MU * (1 + e)) - R_EARTH
    a = -MU / (2 * energy)
    return a * (1 + e) - R_EARTH, a * (1 - e) - R_EARTH


def stage_names(rocket):
    """Broadcast-style event names for each stage's ignition/cutoff."""
    n = len(rocket.stages)
    cut, ign = [], []
    for i in range(n):
        if i == 0:
            cut.append("MECO" if n > 1 else "Main engine cutoff")
            ign.append("Liftoff")
        elif i == n - 1:
            cut.append("SECO" if n == 2 else f"Stage {i+1} cutoff")
            ign.append("Second stage ignition" if n == 2 else f"Stage {i+1} ignition")
        else:
            cut.append(f"Stage {i+1} cutoff")
            ign.append(f"Stage {i+1} ignition")
    return cut, ign


def simulate(rocket: RocketDef, payload_t=None, target_km=None, spin=True, coast_s=1800, mission=None):
    res = Result(rocket)
    res.mission = mission
    ms = mission
    payload = (rocket.payload_t if payload_t is None else payload_t) * 1000
    target = (rocket.target_km if target_km is None else target_km) * 1000
    cut_peri = (ms.cut_peri_km * 1000) if (ms and ms.cut_peri_km is not None) else (target if target > 0 else None)

    def core_mult(stage, tt):
        if not ms:
            return 1.0
        return max(0.0, 1.0 - sum(f for (te, st_, f) in ms.engine_out if st_ == stage and tt >= te))

    def booster_mult(tt):
        if ms and ms.booster_loss and tt >= ms.booster_loss[0]:
            return 1.0 - ms.booster_loss[1]
        return 1.0
    stages = rocket.stages
    B = rocket.boosters
    diam = max(s.diameter_m for s in stages)
    area = math.pi * diam ** 2 / 4
    if B:
        area += B.count * math.pi * B.diameter_m ** 2 / 4

    fuel = [s.prop_t * 1000 for s in stages]
    bfuel = B.prop_t * 1000 if B else 0.0
    have_b = B is not None
    fairing_on = rocket.fairing_m > 0
    fairing_mass = 0.0   # carried inside stage dry masses already

    # ideal delta-v (rocket equation, vacuum Isp)
    def stack_mass(i, with_b):
        m = payload + sum(s.dry_t * 1000 + s.prop_t * 1000 for s in stages[i:])
        if with_b:
            m += B.count * (B.dry_t + B.prop_t) * 1000
        return m
    dv = 0.0
    for i, s in enumerate(stages):
        isp = sum(E[k].isp_vac * c for k, c in s.engines) / sum(c for _, c in s.engines)
        m0 = stack_mass(i, False)
        m1 = m0 - s.prop_t * 1000
        dv += isp * G0 * math.log(m0 / m1)
    res.delta_v = dv
    res.liftoff_mass_t = stack_mass(0, have_b) / 1000

    x, y = 0.0, R_EARTH
    vx, vy = (SPIN if spin else 0.0), 0.0
    w = (SPIN / R_EARTH) if spin else 0.0
    si = 0
    firing = True
    t = 0.0
    sep_until = None
    done_burn = False
    t_limit = 3 * 3600
    cut_names, ign_names = stage_names(rocket)
    last_rec = -1.0
    maxq_logged = False
    q_prev = 0.0
    stage1_sep_state = None
    cut_state = False
    ms_tumble_p0 = [0.0]

    def mass():
        m = payload + sum(s.dry_t * 1000 for s in stages[si:]) + sum(fuel[si:])
        if have_b:
            m += B.count * (B.dry_t * 1000) + B.count * bfuel
        return m

    def forces(px, py, pvx, pvy, burning):
        """Returns ax, ay, q, thrust_acc, pitch_deg, throttle, p_ratio, mdot_core, mdot_booster."""
        r = math.hypot(px, py)
        alt = r - R_EARTH
        ux, uy = px / r, py / r
        ex, ey = uy, -ux
        ax = -MU * px / r ** 3
        ay = -MU * py / r ** 3
        m = mass()
        avx, avy = w * py, -w * px
        rvx, rvy = pvx - avx, pvy - avy
        vrel = math.hypot(rvx, rvy)
        q = 0.0
        p_ratio = math.exp(-max(alt, 0) / P_SCALE)
        if alt < ATMO_TOP:
            rho = RHO0 * math.exp(-max(alt, 0) / H_SCALE)
            q = 0.5 * rho * vrel * vrel
            if vrel > 0:
                d = q * CD * area / m
                ax -= d * rvx / vrel
                ay -= d * rvy / vrel
        if not burning:
            return ax, ay, q, 0.0, None, 0.0, p_ratio, 0.0, 0.0
        st = stages[si]
        thr = (st.throttle_with_boosters if (have_b and si == 0 and alt > 6000) else 1.0) * core_mult(si, t)
        F = 0.0
        md = 0.0
        for k, c in st.engines:
            f, mdot = engine_thrust(k, p_ratio)
            F += f * c * thr
            md += mdot * c * thr
        mdb = 0.0
        if have_b and si == 0:
            f, mdot = engine_thrust(B.engine, p_ratio)
            bm = booster_mult(t)
            F += f * B.engines_each * B.count * bm
            mdb = mdot * B.engines_each * bm  # per booster
        a_th = F / m
        # --- steering ---
        h0, h1 = 1000.0, rocket.turn_end_km * 1000
        if alt < h0:
            p = 0.0
        elif alt < h1:
            p = math.radians(rocket.end_pitch) * ((alt - h0) / (h1 - h0)) ** rocket.turn_shape
        elif si == 0 and len(stages) > 1 and rocket.climb_ms < 0:
            # first stage above the turn: follow the flight path, never below the horizon
            v = math.hypot(rvx, rvy) or 1.0
            p = min(math.acos(max(-1.0, min(1.0, (rvx * ux + rvy * uy) / v))), math.pi / 2)
        else:
            # steer the climb rate: lower stages hand over still climbing at climb_ms,
            # the last stage aims for the target altitude; the rest of the thrust builds speed
            vrad = pvx * ux + pvy * uy
            vh = pvx * ex + pvy * ey
            g_eff = MU / r ** 2 - vh * vh / r
            last = si == len(stages) - 1
            vr_des = (target - alt) / 120.0 + (0.0 if last else max(rocket.climb_ms, 0.0))
            vr_des = max(-150.0, min(2000.0, vr_des))
            need = g_eff + (vr_des - vrad) / 50.0
            lo = -0.6 if (alt > target * 0.9 and vrad > 0 and a_th > 5.5) else -0.25
            s_ = max(lo, min(0.8, need / max(a_th, 0.1)))
            p = math.pi / 2 - math.asin(s_)
        if ms and ms.tumble_t is not None and t >= ms.tumble_t:
            p = math.radians(ms_tumble_p0[0]) + (t - ms.tumble_t) * 0.9   # spinning end over end
        dx, dy = math.cos(p) * ux + math.sin(p) * ex, math.cos(p) * uy + math.sin(p) * ey
        ax += a_th * dx
        ay += a_th * dy
        return ax, ay, q, a_th, math.degrees(p) % 360, thr, p_ratio, md, mdb

    def rec(f):
        nonlocal last_rec
        r = math.hypot(x, y)
        ax, ay, q, a_th, pitch, thr, pr = f[0], f[1], f[2], f[3], f[4], f[5], f[6]
        if pitch is None:
            # coasting: nose follows the velocity
            ux, uy = x / r, y / r
            v = math.hypot(vx, vy) or 1
            cosang = max(-1, min(1, (vx * ux + vy * uy) / v))
            pitch = math.degrees(math.acos(cosang))
        drag_g = 0.0
        res.samples.append(Sample(t, x, y, vx, vy, r - R_EARTH, math.hypot(vx, vy), pitch, q,
                                  a_th / G0, si if f[3] > 0 else -1, have_b, f[3] > 0, thr, pr,
                                  math.atan2(x, y) * R_EARTH))
        last_rec = t

    res.events.append(Event(0, "liftoff", "Liftoff"))
    f0 = forces(x, y, vx, vy, True)
    res.liftoff_thrust_kn = f0[3] * mass() / 1000
    rec(f0)

    while t < t_limit:
        burning = (not done_burn) and sep_until is None
        if sep_until is not None and t >= sep_until:
            sep_until = None
            if ms and ms.no_ignite == si:
                done_burn = True
                burning = False
                res.events.append(Event(t, "noign", f"{stages[si].name} fails to ignite"))
            else:
                burning = True
                res.events.append(Event(t, f"ign{si}", ign_names[si]))
        if ms and ms.failure_t is not None and t >= ms.failure_t:
            res.events.append(Event(t, "lost", ms.failure_text or "Vehicle lost"))
            res.outcome = "lost"
            res.lost_t = t
            break
        r = math.hypot(x, y)
        alt = r - R_EARTH
        if burning or sep_until is not None:
            dt = 0.05
        else:
            dt = 0.5 if alt < ATMO_TOP else min(10.0, max(1.0, alt / 20000))

        def d(px, py, pvx, pvy):
            f = forces(px, py, pvx, pvy, burning)
            return pvx, pvy, f[0], f[1], f

        k1 = d(x, y, vx, vy)
        k2 = d(x + k1[0] * dt / 2, y + k1[1] * dt / 2, vx + k1[2] * dt / 2, vy + k1[3] * dt / 2)
        k3 = d(x + k2[0] * dt / 2, y + k2[1] * dt / 2, vx + k2[2] * dt / 2, vy + k2[3] * dt / 2)
        k4 = d(x + k3[0] * dt, y + k3[1] * dt, vx + k3[2] * dt, vy + k3[3] * dt)
        x += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        y += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        vx += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
        vy += dt / 6 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3])
        t += dt
        f = k1[4]
        q = f[2]
        if q > res.max_q and not done_burn:
            res.max_q, res.max_q_t = q, t
        if f[3] / G0 > res.max_g:
            res.max_g = f[3] / G0

        if fairing_on and alt > 110_000 and q < 50:
            fairing_on = False
            res.events.append(Event(t, "fairing", "Fairing separation"))

        if burning:
            fuel[si] -= f[7] * dt
            if have_b and si == 0:
                bfuel -= f[8] * dt
                if bfuel <= 0:
                    have_b = False
                    res.events.append(Event(t, "bsep", "Booster separation"))
            # orbit reached?
            final_ok = si == len(stages) - 1 or si > 0
            if cut_peri is not None and (si > 0 or len(stages) == 1):
                apo, peri = apsides(x, y, vx, vy)
                if peri >= cut_peri and apo > 100_000:
                    res.events.append(Event(t, f"cut{si}", cut_names[-1] if si == len(stages) - 1 else cut_names[si]))
                    res.events.append(Event(t, "orbit", "On planned trajectory" if (ms and ms.cut_peri_km is not None and ms.cut_peri_km < 0) else "Orbit insertion"))
                    res.orbit_t = t
                    res.apoapsis, res.periapsis = apo, peri
                    cut_state = True
                    done_burn = True
                    t_limit = t + coast_s
            if not done_burn and fuel[si] <= 0 and ms and ms.no_separation:
                fuel[si] = 0
                done_burn = True
                res.events.append(Event(t, "cut0", "Booster out of propellant"))
            if not done_burn and fuel[si] <= 0:
                fuel[si] = 0
                res.events.append(Event(t, f"cut{si}", cut_names[si]))
                if have_b and si == 0:
                    have_b = False
                    res.events.append(Event(t, "bsep", "Booster separation"))
                if si == 0:
                    stage1_sep_state = (t, x, y, vx, vy)
                si += 1
                if si < len(stages):
                    res.events.append(Event(t + 0.5, f"sep{si}", "Stage separation"))
                    sep_until = t + SEP_COAST
                else:
                    done_burn = True
                    t_limit = t + coast_s

        if t - last_rec >= (0.25 if (burning or sep_until) else max(dt, 4.0)):
            rec(f)

        if r < R_EARTH - 10 and t > 2:
            planned = ms and ms.cut_peri_km is not None and ms.cut_peri_km < 0 and done_burn
            res.outcome = "suborbital-planned" if planned else "crash"
            res.events.append(Event(t, "splash", "Splashdown") if planned else Event(t, "impact", "Vehicle lost"))
            rec(f)
            break
        if r > 40 * R_EARTH:
            res.outcome = "escape"
            break
    if res.outcome != "lost":
        rec(forces(x, y, vx, vy, False))

    if not cut_state or res.outcome != "suborbital-planned":
        if not cut_state:
            res.apoapsis, res.periapsis = apsides(x, y, vx, vy)
    if res.max_q > 1000:
        res.events.append(Event(res.max_q_t, "maxq", "Max-Q"))
    if res.periapsis > ATMO_TOP and not any(e.key == "orbit" for e in res.events):
        burn_end = max(e.t for e in res.events if e.key.startswith("cut"))
        res.events.append(Event(burn_end, "orbit", "Orbit insertion"))
        res.orbit_t = burn_end
    if ms and ms.cut_peri_km is not None and ms.cut_peri_km < 0 and res.outcome != "lost":
        res.outcome = "suborbital-planned"
    if not res.outcome:
        res.outcome = "orbit" if res.periapsis > ATMO_TOP else ("suborbital" if res.periapsis < 0 else "low orbit")
    res.events.sort(key=lambda e: e.t)

    if stage1_sep_state:
        res.stage1_track = ballistic(stage1_sep_state, stages[0].dry_t * 1000, stages[0].diameter_m, w)
    return res


def ballistic(state, mass, diam, w):
    """Follow the spent first stage after separation until it falls back."""
    t, x, y, vx, vy = state
    area = math.pi * diam ** 2 / 4 * 3.0   # tumbling, broadside-ish
    out = []
    for _ in range(20000):
        r = math.hypot(x, y)
        alt = r - R_EARTH
        out.append((t, alt, math.hypot(vx, vy)))
        if alt < 0:
            break
        ax, ay = -MU * x / r ** 3, -MU * y / r ** 3
        if alt < ATMO_TOP:
            rho = RHO0 * math.exp(-alt / H_SCALE)
            avx, avy = w * y, -w * x
            rvx, rvy = vx - avx, vy - avy
            v = math.hypot(rvx, rvy)
            dd = 0.5 * rho * v * v * 1.0 * area / mass
            if v > 0:
                ax -= dd * rvx / v
                ay -= dd * rvy / v
        dt = 0.5
        vx += ax * dt
        vy += ay * dt
        x += vx * dt
        y += vy * dt
        t += dt
    return out[::2]
