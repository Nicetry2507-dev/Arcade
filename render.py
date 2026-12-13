"""Livestream-style mission view, drawn with Pillow (no tkinter here, so it is testable headless).

MissionRenderer(result).frame(t) -> 1280x720 RGB image:
  rocket camera with animated plumes, sky turning to space, clouds, pad, Earth's limb,
  stage/booster/fairing separation, telemetry gauges, engine maps, event timeline,
  an engine-cam window (bottom right) and a mini map of the trajectory.
"""
import bisect
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont

from rockets import E
import physics as P

W, H = 1280, 720
BAND = 158                       # height of the telemetry band
WHITE = (255, 255, 255)
DIM = (150, 160, 185)
ORANGE = (255, 170, 70)

PLUME = {  # outer, inner colour of the flame by propellant
    "kerolox": ((255, 120, 30), (255, 236, 170)),
    "methalox": ((120, 110, 255), (255, 200, 140)),
    "hydrolox": ((90, 140, 255), (225, 235, 255)),
    "solid": ((255, 170, 60), (255, 252, 235)),
    "hypergolic": ((255, 150, 90), (255, 230, 200)),
}


# ---------------------------------------------------------------- fonts
_font_cache = {}


def font(size, bold=False):
    key = (size, bold)
    if key in _font_cache:
        return _font_cache[key]
    names = (["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"])
    f = None
    for n in names:
        try:
            f = ImageFont.truetype(n, size)
            break
        except OSError:
            pass
    if f is None:
        try:
            import matplotlib
            d = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
            f = ImageFont.truetype(os.path.join(d, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), size)
        except Exception:
            f = ImageFont.load_default()
    _font_cache[key] = f
    return f


def lerp(a, b, k):
    return a + (b - a) * k


def lerpc(c1, c2, k):
    return tuple(int(lerp(a, b, k)) for a, b in zip(c1, c2))


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


# ---------------------------------------------------------------- engine layouts
def layout_points(layout, n):
    pts = []
    if layout == "octaweb":
        pts = [(0, 0)] + [(0.62 * math.cos(a), 0.62 * math.sin(a)) for a in [i * math.pi / 4 for i in range(8)]]
    elif layout == "starship33":
        for cnt, r, off in [(3, 0.17, 0.3), (10, 0.47, 0.0), (20, 0.84, 0.1)]:
            pts += [(r * math.cos(off + i * 2 * math.pi / cnt), r * math.sin(off + i * 2 * math.pi / cnt)) for i in range(cnt)]
    elif layout == "ship6":
        pts = [(0.27 * math.cos(a), 0.27 * math.sin(a)) for a in [math.pi / 2 + i * 2 * math.pi / 3 for i in range(3)]]
        pts += [(0.66 * math.cos(a), 0.66 * math.sin(a)) for a in [-math.pi / 2 + i * 2 * math.pi / 3 for i in range(3)]]
    elif layout == "cross5":
        pts = [(0, 0)] + [(0.6 * math.cos(a), 0.6 * math.sin(a)) for a in [math.pi / 4 + i * math.pi / 2 for i in range(4)]]
    elif layout == "square4":
        pts = [(0.48 * math.cos(a), 0.48 * math.sin(a)) for a in [math.pi / 4 + i * math.pi / 2 for i in range(4)]]
    elif layout == "triangle3":
        pts = [(0, -0.45), (-0.45, 0.35), (0.45, 0.35)]
    elif layout == "hex7":
        pts = [(0, 0)] + [(0.62 * math.cos(a), 0.62 * math.sin(a)) for a in [i * math.pi / 3 for i in range(6)]]
    if len(pts) != n:
        if n == 1:
            pts = [(0, 0)]
        elif n == 2:
            pts = [(-0.4, 0), (0.4, 0)]
        else:
            pts = [(0.55 * math.cos(i * 2 * math.pi / n), 0.55 * math.sin(i * 2 * math.pi / n)) for i in range(n)]
    return pts


def stage_engines(stage):
    """List of (engine_key, (x, y)) for every engine of a stage."""
    keys = []
    for k, c in stage.engines:
        keys += [k] * c
    pts = layout_points(stage.layout, len(keys))
    return list(zip(keys, pts))


# ---------------------------------------------------------------- rocket sprite
class Part:
    """A drawn piece of the rocket: image, where its bottom-centre sits, and its engines' nozzle x positions."""
    def __init__(self, img, nozzles):
        self.img = img
        self.nozzles = nozzles   # [(x_px from centre, nozzle width px, fuel, engine key, firing_group)]


def body(d, x0, y0, x1, y1, color, edge_dark=0.55):
    """Cylinder with left-lit shading."""
    w = max(1, int(x1 - x0))
    for i in range(w):
        u = i / max(1, w - 1)
        k = 0.78 + 0.32 * math.sin(math.pi * min(1, u * 1.15)) - (edge_dark * 0.35) * (u ** 3)
        d.line([(x0 + i, y0), (x0 + i, y1)], fill=shade(color, k))


def nose(d, cx, ybase, w, h, color, pointy=False):
    pts = []
    steps = 14
    for i in range(steps + 1):
        u = i / steps
        yy = ybase - h * u
        rr = (w / 2) * (math.sqrt(max(0, 1 - u * u)) if not pointy else (1 - u) ** 0.9)
        pts.append((cx - rr, yy))
    pts += [(cx + x0 - cx + 2 * (cx - x0), y0) for (x0, y0) in reversed(pts)]
    # mirror properly
    left = pts[:steps + 1]
    right = [(2 * cx - x, y) for (x, y) in reversed(left)]
    d.polygon(left + right, fill=shade(color, 0.95))
    d.polygon(left[: steps // 2 + 1] + [(cx, ybase - h * 0.5), (cx, ybase)], fill=shade(color, 1.05))


def bells(d, cx, ybase, total_w, n_visible, bell_h, color=(60, 62, 70)):
    if n_visible <= 0:
        return []
    out = []
    span = total_w * 0.8
    bw = min(total_w / max(1, n_visible) * 0.95, total_w * 0.7)
    for i in range(n_visible):
        x = cx + (0 if n_visible == 1 else -span / 2 + span * i / (n_visible - 1))
        d.polygon([(x - bw * 0.28, ybase), (x + bw * 0.28, ybase), (x + bw * 0.5, ybase + bell_h), (x - bw * 0.5, ybase + bell_h)],
                  fill=color)
        d.line([(x - bw * 0.5, ybase + bell_h), (x + bw * 0.5, ybase + bell_h)], fill=(30, 30, 34), width=2)
        out.append((x, bw))
    return out


def visible_engine_x(stage, n_max=7):
    """Side-view x positions (-1..1) of distinct engine columns."""
    xs = sorted({round(p[0], 1) for _, p in stage_engines(stage)})
    if len(xs) > n_max:
        xs = [xs[int(i * (len(xs) - 1) / (n_max - 1))] for i in range(n_max)]
    return xs


def build_stack(rocket, si, boosters, fairing, ppm):
    """Draw the rocket from stage `si` upward. Returns Part with origin = bottom-centre at (img.width/2, img.height - pad)."""
    st = rocket.stages
    core_w = max(s.diameter_m for s in st[si:]) * ppm
    bw = rocket.boosters.diameter_m * ppm if (boosters and rocket.boosters) else 0
    total_h = sum(s.length_m for s in st[si:]) * ppm + (rocket.fairing_m * ppm if (fairing and rocket.fairing_m) else 0)
    if not rocket.fairing_m or not fairing:
        total_h += st[-1].diameter_m * ppm * 1.3   # nose of the top stage
    Wd = int(core_w + 2 * bw + 40 + (core_w * 1.2 if rocket.shuttle else 0))
    pad = int(max(12, core_w * 0.6))
    Hd = int(total_h + pad + 10)
    img = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = Wd / 2
    y = Hd - pad
    nozzles = []
    bell_h = max(3, st[si].diameter_m * ppm * 0.28)

    # boosters behind/beside the core
    if boosters and rocket.boosters:
        B = rocket.boosters
        bh = B.length_m * ppm
        col = hexc(B.color)
        for side in (-1, 1):
            bx = cx + side * (core_w / 2 + bw / 2 - 1)
            body(d, bx - bw / 2, y - bh, bx + bw / 2, y, col)
            nose(d, bx, y - bh, bw, bw * (1.6 if E[B.engine].fuel == "solid" else 1.0), col, pointy=E[B.engine].fuel == "solid")
            if B.accent and B.accent != B.color:
                d.rectangle([bx - bw / 2, y - bh * 0.92, bx + bw / 2, y - bh * 0.86], fill=hexc(B.accent))
            if E[B.engine].fuel == "solid":
                d.polygon([(bx - bw * 0.3, y), (bx + bw * 0.3, y), (bx + bw * 0.42, y + bell_h * 1.2), (bx - bw * 0.42, y + bell_h * 1.2)], fill=(55, 55, 60))
                nozzles.append((bx - cx, bw * 0.84, "solid", B.engine, "booster"))
            else:
                for xx, w_ in bells(d, bx, y, bw, min(3, B.engines_each), bell_h):
                    nozzles.append((xx - cx, w_, E[B.engine].fuel, B.engine, "booster"))

    # core stages, bottom first
    for i in range(si, len(st)):
        s = st[i]
        w = s.diameter_m * ppm
        h = s.length_m * ppm
        col = hexc(s.color)
        if rocket.shuttle:
            col = hexc(s.color)
        body(d, cx - w / 2, y - h, cx + w / 2, y, col)
        if s.accent and s.accent != s.color and not rocket.shuttle:
            # interstage / roll pattern band near the top of each stage
            d.rectangle([cx - w / 2, y - h, cx + w / 2, y - h + max(2, h * 0.1)], fill=hexc(s.accent))
            if rocket.name.startswith("Saturn"):
                d.rectangle([cx - w / 2, y - h * 0.55, cx - w * 0.05, y - h * 0.4], fill=hexc(s.accent))
        if i == si:
            fuel = E[s.engines[0][0]].fuel
            if rocket.shuttle:
                pass
            else:
                xs = visible_engine_x(s)
                for xx, w_ in bells(d, cx, y, w * 0.95, len(xs), bell_h):
                    nozzles.append((xx - cx, w_, fuel, s.engines[0][0], "core"))
        if rocket.name.startswith("Starship") and i == 0:
            for side in (-1, 1):  # grid fins
                xa, xb = sorted([cx + side * w / 2, cx + side * (w / 2 + w * 0.12)])
                d.rectangle([xa, y - h + 6, xb, y - h + 6 + w * 0.12], fill=(90, 92, 98))
        if rocket.name.startswith("Starship") and i == 1:
            for side in (-1, 1):  # flaps
                d.polygon([(cx + side * w / 2, y - h * 0.15), (cx + side * (w / 2 + w * 0.18), y - h * 0.05), (cx + side * w / 2, y)], fill=(70, 70, 74))
                d.polygon([(cx + side * w / 2, y - h * 0.92), (cx + side * (w / 2 + w * 0.13), y - h * 0.86), (cx + side * w / 2, y - h * 0.76)], fill=(70, 70, 74))
        y -= h

    # orbiter for the Shuttle (on the front-right of the tank)
    if rocket.shuttle:
        s = st[0]
        w = s.diameter_m * ppm
        ox = cx + w / 2 + w * 0.15
        ol = 37 * ppm
        ow = w * 0.55
        base = Hd - pad
        top = base - ol
        body(d, ox - ow / 2, top + ow, ox + ow / 2, base - ow * 0.2, (238, 238, 238))
        nose(d, ox, top + ow, ow, ow * 1.3, (238, 238, 238))
        d.polygon([(ox - ow / 2, base - ol * 0.45), (ox + ow / 2 + ow * 1.1, base - ow * 0.2), (ox - ow / 2, base - ow * 0.2)], fill=(215, 215, 215))
        d.polygon([(ox + ow * 0.1, base - ow * 0.2), (ox + ow * 0.9, base - ow * 0.2), (ox + ow * 0.75, base - ol * 0.22), (ox + ow * 0.25, base - ol * 0.22)], fill=(225, 225, 225))
        d.rectangle([ox - ow / 2, base - ol * 0.95, ox - ow * 0.32, base - ow * 0.2], fill=(25, 25, 28))  # black belly tiles
        for xx, w_ in bells(d, ox, base - ow * 0.2, ow, 3, bell_h * 0.9):
            nozzles.append((xx - cx, w_, "hydrolox", "rs25", "core"))
        nose(d, cx, y, w, w * 1.0, hexc(s.color))
    elif fairing and rocket.fairing_m:
        fw = max(s.diameter_m for s in st[si:]) * ppm
        fh = rocket.fairing_m * ppm
        col = hexc(rocket.fairing_color)
        body(d, cx - fw / 2, y - fh * 0.45, cx + fw / 2, y, col)
        nose(d, cx, y - fh * 0.45, fw, fh * 0.55, col)
        if rocket.name.startswith("Saturn"):  # launch escape tower
            d.line([(cx, y - fh), (cx, y - fh - fh * 0.5)], fill=(200, 60, 40), width=max(1, int(fw * 0.06)))
    else:
        tw = st[-1].diameter_m * ppm
        nose(d, cx, y, tw, tw * 1.3, hexc(st[-1].color), pointy=rocket.name.startswith("Starship"))
    return Part(img, nozzles), pad


def single(rocket, kind, ppm):
    """Sprite of a dropped piece: 'stage0', 'booster', 'fairing'."""
    if kind == "booster":
        B = rocket.boosters
        bw, bh = B.diameter_m * ppm, B.length_m * ppm
        img = Image.new("RGBA", (int(bw + 10), int(bh + bw * 1.8 + 10)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        cx = img.width / 2
        y = img.height - 5
        body(d, cx - bw / 2, y - bh, cx + bw / 2, y, hexc(B.color))
        nose(d, cx, y - bh, bw, bw * 1.5, hexc(B.color), pointy=True)
        return img
    if kind == "fairing":
        fw = max(s.diameter_m for s in rocket.stages[1:] or rocket.stages) * ppm / 2
        fh = rocket.fairing_m * ppm
        img = Image.new("RGBA", (int(fw + 6), int(fh + 6)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.polygon([(3, fh), (fw, fh), (fw, 3), (3, fh * 0.5)], fill=shade(hexc(rocket.fairing_color), 0.95))
        return img
    s = rocket.stages[0]
    w, h = s.diameter_m * ppm, s.length_m * ppm
    img = Image.new("RGBA", (int(w + 10), int(h + 10)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    body(d, 5, 5, 5 + w, 5 + h, hexc(s.color))
    if s.accent != s.color:
        d.rectangle([5, 5, 5 + w, 5 + max(2, h * 0.1)], fill=hexc(s.accent))
    return img


# ---------------------------------------------------------------- the renderer
class MissionRenderer:
    def __init__(self, result):
        self.r = result
        self.rocket = result.rocket
        self.S = result.samples
        self.ts = [s.t for s in self.S]
        rk = self.rocket
        tall = sum(s.length_m for s in rk.stages) + rk.fairing_m + 6
        self.ppm = (H - BAND) * 0.5 / tall
        self.cache = {}
        rnd = random.Random(7)
        self.stars = [(rnd.random() * W, rnd.random() * (H - BAND), rnd.random()) for _ in range(260)]
        self.clouds = [(rnd.uniform(-0.2, 1.2) * W, rnd.uniform(900, 9000), rnd.uniform(90, 260), rnd.uniform(18, 46)) for _ in range(26)]
        self.ev = sorted(result.events, key=lambda e: e.t)
        self.sep_t = [e.t for e in self.ev if e.key.startswith("sep")]
        self.bsep_t = next((e.t for e in self.ev if e.key == "bsep"), None)
        self.fair_t = next((e.t for e in self.ev if e.key == "fairing"), None)
        self.s1 = result.stage1_track
        self._static_hud = self._make_static_hud()
        self.sky_cache = {}
        self.mission = getattr(result, "mission", None)
        self.lost_t = getattr(result, "lost_t", None)
        self.captions = []
        if self.mission:
            evt = {e.key: e.t for e in self.ev}
            for when, text in self.mission.captions:
                if isinstance(when, str):
                    k = when[1:]
                    if k not in evt:
                        continue
                    when = evt[k] + 1.0
                self.captions.append((when, text))
            self.captions.sort()

    # ---- telemetry
    def at(self, t):
        i = bisect.bisect_right(self.ts, t) - 1
        i = max(0, min(i, len(self.S) - 1))
        a = self.S[i]
        if i + 1 < len(self.S):
            b = self.S[i + 1]
            k = 0 if b.t == a.t else max(0.0, min(1.0, (t - a.t) / (b.t - a.t)))
            return a, b, k
        return a, a, 0.0

    def tele(self, t):
        a, b, k = self.at(t)
        w = P.SPIN / P.R_EARTH
        def rel(s):
            return math.hypot(s.vx - w * s.y, s.vy + w * s.x)
        pb = b.pitch if abs(b.pitch - a.pitch) < 180 else a.pitch
        return dict(alt=lerp(a.alt, b.alt, k), speed=lerp(rel(a), rel(b), k), pitch=lerp(a.pitch, pb, k),
                    q=lerp(a.q, b.q, k), g=lerp(a.g, b.g, k), stage=a.stage, boosters=a.boosters, firing=a.firing,
                    throttle=a.throttle, p=lerp(a.p_ratio, b.p_ratio, k), down=lerp(a.downrange, b.downrange, k),
                    x=lerp(a.x, b.x, k), y=lerp(a.y, b.y, k))

    def stage_index(self, t):
        return sum(1 for ts in self.sep_t if t >= ts)

    def s1_tele(self, t, main):
        if not self.s1 or t < self.s1[0][0]:
            return main["alt"], main["speed"]
        i = bisect.bisect_right([p[0] for p in self.s1], t) - 1
        i = max(0, min(i, len(self.s1) - 1))
        return self.s1[i][1], self.s1[i][2]

    # ---- background
    def sky(self, alt):
        key = int(min(alt, 150_000) / 1500)
        if key in self.sky_cache:
            return self.sky_cache[key].copy()
        a = key * 1500
        stops = [(0, (52, 112, 196), (156, 199, 238)), (10_000, (28, 72, 150), (104, 160, 220)),
                 (30_000, (10, 28, 70), (44, 93, 158)), (60_000, (2, 4, 14), (14, 42, 85)), (100_000, (0, 0, 2), (5, 10, 24))]
        for j in range(len(stops) - 1):
            if a <= stops[j + 1][0]:
                k = (a - stops[j][0]) / (stops[j + 1][0] - stops[j][0])
                top, bot = lerpc(stops[j][1], stops[j + 1][1], k), lerpc(stops[j][2], stops[j + 1][2], k)
                break
        else:
            top, bot = stops[-1][1], stops[-1][2]
        col = Image.new("RGB", (1, 64))
        for yy in range(64):
            col.putpixel((0, yy), lerpc(top, bot, yy / 63))
        img = col.resize((W, H), Image.BILINEAR)
        self.sky_cache[key] = img
        return img.copy()

    # ---- frame
    def frame(self, t, anim=None):
        anim = t if anim is None else anim
        T = self.tele(max(t, 0.0))
        if t < 0:
            T["firing"] = t > -2.5          # engines light a moment before liftoff
            T["boosters"] = True
        lost = self.lost_t is not None and t >= self.lost_t
        boom = lost and (self.mission is None or self.mission.failure_kind == "explode")
        if lost:
            T["firing"] = False
        alt = T["alt"]
        img = self.sky(alt)
        d = ImageDraw.Draw(img, "RGBA")
        rnd = random.Random(int(anim * 30))

        # stars
        sa = max(0.0, min(1.0, (alt - 35_000) / 40_000))
        if sa > 0:
            for (sx, sy, b) in self.stars:
                v = int(255 * sa * (0.35 + 0.65 * b))
                d.point((sx, sy), fill=(v, v, v))
                if b > 0.93:
                    d.point((sx + 1, sy), fill=(v, v, v))

        # Earth's limb once high enough
        if alt > 25_000:
            k = min(1.0, (alt - 25_000) / 250_000)
            limb_y = (H - BAND) - 10 - k * 170
            R = W * (5.0 - 3.2 * k)
            cxp, cyp = W / 2 + T["down"] / 1e6 * 0, limb_y + R
            for gw, col in [(26, (60, 140, 255, 40)), (14, (90, 170, 255, 70)), (6, (160, 210, 255, 110))]:
                d.ellipse([cxp - R - gw, cyp - R - gw, cxp + R + gw, cyp + R + gw], outline=col, width=gw)
            d.ellipse([cxp - R, cyp - R, cxp + R, cyp + R], fill=(18, 52, 110))
            d.ellipse([cxp - R + 30, cyp - R + 18, cxp + R - 30, cyp + R], fill=(24, 68, 135))
            # a few cloud streaks on the planet
            for j in range(9):
                ox = ((j * 173 + T["down"] / 900) % (W + 400)) - 200
                d.ellipse([ox, limb_y + 24 + j * 9, ox + 160 + j * 11, limb_y + 30 + j * 9], fill=(235, 240, 250, 60))

        # rocket screen position: rises off the pad, then the camera follows
        base_y_pad = (H - BAND) - 40
        follow_y = (H - BAND) * 0.62
        rise = alt * self.ppm
        rocket_y = max(follow_y, base_y_pad - rise)
        ground_y = rocket_y + rise
        if ground_y < H + 300:
            self._ground(d, ground_y, anim)

        # clouds (parallax)
        for (cx, calt, cw, ch) in self.clouds:
            sy = rocket_y + (alt - calt) * 0.09
            if -100 < sy < H:
                x = cx - T["down"] * 0.004
                d.ellipse([x, sy, x + cw, sy + ch], fill=(255, 255, 255, 150))
                d.ellipse([x + cw * 0.25, sy - ch * 0.4, x + cw * 0.8, sy + ch * 0.6], fill=(255, 255, 255, 120))

        # smoke column low down
        if alt < 25_000 and t < 200:
            self._smoke(img, rocket_y, ground_y, T, anim)

        # debris: separated pieces drift away
        self._debris(img, t, rocket_y, T)

        # rocket + plume (or what is left of it)
        if not boom:
            self._rocket(img, t, anim, rocket_y, T, fade=(max(0.0, 1 - (t - self.lost_t) / 6) if lost else 1.0))
        if boom:
            self._explosion(img, t - self.lost_t, rocket_y)

        # overlays
        self._hud(img, t, T)
        self._engine_cam(img, t, anim, T)
        self._minimap(img, t)
        if self.mission:
            self._caption(img, t)
        return img

    def _explosion(self, img, dt, ry):
        layer = Image.new("RGBA", (W // 2, H // 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        cx, cy = W / 4, (ry - self.ppm * 20) / 2
        rnd = random.Random(11)
        k = min(1.0, dt / 1.2)
        fade = max(0.0, 1 - dt / 9)
        # smoke cloud
        for j in range(14):
            a = rnd.uniform(0, 6.28)
            rr = (20 + 70 * k) * rnd.uniform(0.4, 1.0)
            x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr + dt * 4
            sz = (16 + 40 * k) * rnd.uniform(0.6, 1.2)
            g = int(70 + 40 * rnd.random())
            d.ellipse([x - sz, y - sz, x + sz, y + sz], fill=(g, g, g, int(170 * fade)))
        # fireball
        if dt < 3.5:
            f2 = max(0.0, 1 - dt / 3.5)
            for rr_, col in [(60, (255, 120, 30)), (38, (255, 200, 80)), (18, (255, 250, 220))]:
                rad = rr_ * (0.4 + 1.2 * k)
                d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=col + (int(235 * f2),))
        layer = layer.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
        img.paste(layer, (0, 0), layer)
        # burning debris streaks
        d2 = ImageDraw.Draw(img, "RGBA")
        for j in range(26):
            ang = rnd.uniform(0, 6.28)
            sp = rnd.uniform(40, 160)
            x = W / 2 + math.cos(ang) * sp * dt
            y = cy * 2 + math.sin(ang) * sp * dt + 25 * dt * dt
            a = int(255 * fade)
            d2.line([(x, y), (x - math.cos(ang) * 14, y - math.sin(ang) * 14 - 6)], fill=(255, 170, 60, a), width=2)

    def _caption(self, img, t):
        m = self.mission
        d = ImageDraw.Draw(img, "RGBA")
        x0, y0 = 20, 20
        d.rounded_rectangle([x0, y0, x0 + 470, y0 + 58], 8, fill=(4, 6, 12, 185))
        d.text((x0 + 14, y0 + 10), m.name.upper(), fill=WHITE, font=font(17, True))
        d.text((x0 + 14, y0 + 34), f"{m.date}  ·  {m.payload}"[:68], fill=DIM, font=font(12))
        cur = None
        for when, text in self.captions:
            if t >= when:
                cur = (when, text)
        if self.lost_t is not None and t >= self.lost_t:
            cur = (self.lost_t, m.failure_text or "Vehicle lost")
            col = (255, 110, 90)
        else:
            col = ORANGE
        if cur and t - cur[0] < 14:
            words = cur[1].split()
            lines, line = [], ""
            for w_ in words:
                if len(line) + len(w_) > 54:
                    lines.append(line)
                    line = w_
                else:
                    line = (line + " " + w_).strip()
            lines.append(line)
            h = 16 + 22 * len(lines)
            d.rounded_rectangle([x0, y0 + 66, x0 + 470, y0 + 66 + h], 8, fill=(4, 6, 12, 185))
            d.rectangle([x0, y0 + 66, x0 + 4, y0 + 66 + h], fill=col)
            for i, ln in enumerate(lines):
                d.text((x0 + 16, y0 + 74 + i * 22), ln, fill=WHITE, font=font(15, True))

    def _ground(self, d, gy, anim):
        if gy < H:
            d.rectangle([0, gy, W, H], fill=(58, 70, 58))
        d.rectangle([0, gy, W, gy + 8], fill=(120, 120, 112))
        # pad structure and tower
        cx = W / 2
        d.rectangle([cx - 90, gy - 14, cx + 90, gy], fill=(110, 110, 108))
        tw = 26
        th = sum(s.length_m for s in self.rocket.stages) * self.ppm * 0.95
        tx = cx - max(s.diameter_m for s in self.rocket.stages) * self.ppm / 2 - 60 - (self.rocket.boosters.diameter_m * self.ppm if self.rocket.boosters else 0)
        d.rectangle([tx, gy - th, tx + tw, gy - 14], outline=(150, 40, 30), width=3)
        for k in range(int(th // 18)):
            yy = gy - 14 - k * 18
            d.line([(tx, yy), (tx + tw, yy - 18)], fill=(150, 40, 30), width=2)
        # water deluge / steam at the pad
        d.ellipse([cx - 260, gy - 70, cx + 260, gy + 40], fill=(235, 235, 235, 110))

    def _smoke(self, img, rocket_y, ground_y, T, anim):
        k = max(0.0, 1 - T["alt"] / 25_000)
        layer = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        fuelsolid = self.rocket.boosters is not None and E[self.rocket.boosters.engine].fuel == "solid" and T["boosters"]
        n = 34
        top = rocket_y + 60
        for i in range(n):
            u = i / n
            y = lerp(top, min(ground_y, H), u)
            wob = math.sin(anim * 1.3 + i * 0.7) * 10 * u
            r = (18 + 120 * u) * (1.4 if fuelsolid else 0.8)
            a = int(200 * k * (1 - u * 0.6) * (1 if fuelsolid else 0.45))
            c = 235 - int(40 * u)
            d.ellipse([(W / 2 + wob - r) / 4, (y - r * 0.6) / 4, (W / 2 + wob + r) / 4, (y + r * 0.6) / 4], fill=(c, c, c, a))
        layer = layer.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
        img.paste(layer, (0, 0), layer)

    def _part(self, si, boosters, fairing):
        key = (si, boosters, fairing)
        if key not in self.cache:
            self.cache[key] = build_stack(self.rocket, si, boosters, fairing, self.ppm)
        return self.cache[key]

    def _rocket(self, img, t, anim, rocket_y, T, fade=1.0):
        si = min(self.stage_index(t), len(self.rocket.stages) - 1)
        fairing = bool(self.rocket.fairing_m) and (self.fair_t is None or t < self.fair_t)
        part, pad = self._part(si, T["boosters"], fairing)
        spr = part.img
        # big local canvas: rocket above, plume below the nozzles
        plume_len = int(max(spr.width * 2.2, (H - BAND) * 0.55))
        Lw = int(max(spr.width * 3.2, 260))
        Lh = spr.height + plume_len
        ox = (Lw - spr.width) // 2
        noz_y = spr.height - pad  # nozzle bottom in local coords
        rocket_layer = Image.new("RGBA", (Lw, Lh), (0, 0, 0, 0))
        rocket_layer.paste(spr, (ox, 0), spr)
        flame = Image.new("RGB", (Lw // 2, Lh // 2), (0, 0, 0))
        fd = ImageDraw.Draw(flame)
        firing = T["firing"]
        vac = 1 - T["p"]
        flick = random.Random(int(anim * 40))
        if firing:
            for (nx, nw, fuel, key, grp) in part.nozzles:
                if grp == "booster" and not T["boosters"]:
                    continue
                outer, inner = PLUME.get(fuel, PLUME["kerolox"])
                fx = (Lw / 2 + nx) / 2
                fy = (noz_y + 8) / 2
                ln = (spr.width * (1.1 if fuel != "solid" else 1.8) + 60) * (0.85 + 0.25 * flick.random()) * (1 + 0.8 * vac) / 2
                ww = nw / 2 * (0.9 + 5.5 * vac ** 1.5)
                if fuel == "hydrolox" and vac < 0.5:
                    outer = (150, 170, 255)
                fd.polygon([(fx - nw / 4, fy), (fx + nw / 4, fy), (fx + ww, fy + ln), (fx - ww, fy + ln)], fill=shade(outer, 0.55 + 0.45 * (1 - vac)))
                fd.polygon([(fx - nw / 5, fy), (fx + nw / 5, fy), (fx + ww * 0.45, fy + ln * 0.6), (fx - ww * 0.45, fy + ln * 0.6)], fill=inner)
                if vac < 0.6 and fuel != "solid":  # shock diamonds
                    for k in range(4):
                        yy = fy + ln * (0.15 + 0.17 * k)
                        s_ = nw / 4 * (1 - k * 0.15)
                        fd.polygon([(fx, yy - s_), (fx + s_ * 0.6, yy), (fx, yy + s_), (fx - s_ * 0.6, yy)], fill=(255, 255, 255))
            flame = flame.filter(ImageFilter.GaussianBlur(3 + 4 * vac))
        flame = flame.resize((Lw, Lh), Image.BILINEAR)
        ang = -min(T["pitch"] * 0.6, 55)
        if self.mission and self.mission.tumble_t is not None and t >= self.mission.tumble_t:
            ang = -T["pitch"]
        pivot = (Lw / 2, noz_y - spr.height * 0.35)
        rl = rocket_layer.rotate(ang, resample=Image.BICUBIC, center=pivot, expand=False)
        fl = flame.rotate(ang, resample=Image.BILINEAR, center=pivot, expand=False)
        px = int(W / 2 - Lw / 2)
        py = int(rocket_y - noz_y)
        # additive flame
        x0, y0 = max(0, px), max(0, py)
        x1, y1 = min(W, px + Lw), min(H, py + Lh)
        if x1 > x0 and y1 > y0:
            region = img.crop((x0, y0, x1, y1))
            fpart = fl.crop((x0 - px, y0 - py, x1 - px, y1 - py))
            # flame covers the sky where it is bright (so it stays orange on blue), plus a little glow
            mask = fpart.convert("L").point(lambda v: min(255, v * 2))
            region.paste(fpart, (0, 0), mask)
            region = ImageChops.add(region, fpart.point(lambda v: v // 3))
            img.paste(region, (x0, y0))
        if fade < 1.0:
            rl.putalpha(rl.split()[3].point(lambda v: int(v * fade)))
        img.paste(rl, (px, py), rl)

    def _debris(self, img, t, rocket_y, T):
        items = []
        if self.bsep_t is not None and self.bsep_t <= t < self.bsep_t + 12:
            items += [("booster", self.bsep_t, -1), ("booster", self.bsep_t, 1)]
        for ts in self.sep_t[:1]:
            if ts <= t < ts + 14:
                items.append(("stage0", ts, 0))
        if self.fair_t is not None and self.fair_t <= t < self.fair_t + 10:
            items += [("fairing", self.fair_t, -1), ("fairing", self.fair_t, 1)]
        for kind, t0, side in items:
            key = ("single", kind)
            if key not in self.cache:
                self.cache[key] = single(self.rocket, kind, self.ppm)
            spr = self.cache[key]
            dt = t - t0
            fade = max(0.0, 1 - dt / 12)
            spr2 = spr.rotate(-min(T["pitch"] * 0.6, 55) + side * dt * 9 + (dt * 4 if kind == "stage0" else 0), expand=True)
            if fade < 1:
                a = spr2.split()[3].point(lambda v: int(v * fade))
                spr2.putalpha(a)
            dx = side * (30 + 18 * dt * dt) if kind != "stage0" else -8 * dt * dt
            dy = 10 * dt * dt + (60 if kind == "stage0" else 0) + 30 * dt
            img.paste(spr2, (int(W / 2 - spr2.width / 2 + dx), int(rocket_y - spr2.height / 2 + dy)), spr2)

    # ---- HUD
    def _make_static_hud(self):
        band = Image.new("RGBA", (W, BAND + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        for i in range(BAND + 40):
            a = int(min(1, i / 40) * 215)
            d.line([(0, i), (W, i)], fill=(4, 6, 12, a))
        return band

    def _gauge(self, d, cx, cy, r, value, vmax, label, unit, fmt):
        d.arc([cx - r, cy - r, cx + r, cy + r], 135, 405, fill=(70, 78, 100), width=5)
        k = max(0.0, min(1.0, value / vmax))
        if k > 0.002:
            d.arc([cx - r, cy - r, cx + r, cy + r], 135, 135 + 270 * k, fill=WHITE, width=5)
        txt = fmt.format(value)
        d.text((cx, cy - 6), txt, fill=WHITE, font=font(20, True), anchor="mm")
        d.text((cx, cy + 14), unit, fill=DIM, font=font(11), anchor="mm")
        d.text((cx, cy + r + 6), label, fill=DIM, font=font(11, True), anchor="mm")

    def _engine_map(self, d, cx, cy, r, stage, lit, boosters=None, b_lit=False, label="", n_out=0):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(110, 118, 140), width=2)
        pts = stage_engines(stage)
        er = max(2.2, r * (0.13 if len(pts) > 12 else 0.2 if len(pts) > 5 else 0.3))
        # failed engines: spread around the outer ring (or the centre engine for 5-engine Saturn stages)
        order = list(range(len(pts)))
        if len(pts) == 5:
            order = [0] + order[1:]
        else:
            order = order[::-1]
        dead = set(order[:n_out])
        for idx, (key, (x, y)) in enumerate(pts):
            ex, ey = cx + x * r * 0.85, cy + y * r * 0.85
            if idx in dead:
                d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(90, 20, 20), outline=(255, 90, 80), width=1)
                continue
            if lit:
                d.ellipse([ex - er - 2, ey - er - 2, ex + er + 2, ey + er + 2], fill=(255, 140, 40, 90))
                d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 210, 120))
            else:
                d.ellipse([ex - er, ey - er, ex + er, ey + er], outline=(120, 128, 150), width=1)
        if boosters:
            br = r * 0.42
            for side in (-1, 1):
                bx = cx + side * (r + br + 6)
                if not b_lit and boosters is not True:
                    pass
                d.ellipse([bx - br, cy - br, bx + br, cy + br], outline=(110, 118, 140), width=2)
                e_r = br * 0.45
                if b_lit:
                    d.ellipse([bx - e_r, cy - e_r, bx + e_r, cy + e_r], fill=(255, 210, 120))
                else:
                    d.ellipse([bx - e_r, cy - e_r, bx + e_r, cy + e_r], outline=(120, 128, 150))
        if label:
            d.text((cx, cy + r + 12), label, fill=DIM, font=font(10, True), anchor="mm")

    def _n_out(self, stage_i, t):
        if not self.mission:
            return 0
        frac = sum(f for (te, st_, f) in self.mission.engine_out if st_ == stage_i and t >= te)
        n = sum(c for _, c in self.rocket.stages[stage_i].engines)
        return min(n, int(round(frac * n)))

    def _hud(self, img, t, T):
        img.paste(self._static_hud, (0, H - BAND - 40), self._static_hud)
        d = ImageDraw.Draw(img, "RGBA")
        y0 = H - BAND
        rk = self.rocket
        si = self.stage_index(t)
        nst = len(rk.stages)
        # left: first stage telemetry (follows the booster stage after separation)
        a1, v1 = self.s1_tele(t, T)
        d.text((36, y0 + 10), (rk.stages[0].name).upper(), fill=WHITE, font=font(13, True))
        self._gauge(d, 80, y0 + 82, 44, v1 * 3.6, 30000 if nst > 1 else 30000, "SPEED", "KM/H", "{:,.0f}")
        self._gauge(d, 190, y0 + 82, 44, a1 / 1000, 300, "ALTITUDE", "KM", "{:,.1f}")
        st1_lit = T["firing"] and si == 0
        self._engine_map(d, 300 if not rk.boosters else 320, y0 + 78, 34, rk.stages[0], st1_lit,
                         boosters=rk.boosters is not None and T["boosters"], b_lit=st1_lit and T["boosters"], n_out=self._n_out(0, t))
        # right: upper stage telemetry
        if nst > 1:
            up = rk.stages[max(1, min(si, nst - 1))]
            name = up.name.upper() if nst == 2 else f"UPPER STAGE · {up.name.upper()}"
            d.text((W - 36, y0 + 10), name, fill=WHITE, font=font(13, True), anchor="ra")
            self._gauge(d, W - 190, y0 + 82, 44, T["speed"] * 3.6, 30000, "SPEED", "KM/H", "{:,.0f}")
            self._gauge(d, W - 80, y0 + 82, 44, T["alt"] / 1000, 300 if T["alt"] < 300_000 else 2000, "ALTITUDE", "KM", "{:,.1f}")
            self._engine_map(d, W - 300, y0 + 78, 30, up, T["firing"] and si >= 1, n_out=self._n_out(max(1, min(si, nst - 1)), t))
        # centre: clock and timeline
        sign = "+" if t >= 0 else "-"
        tt = abs(int(t))
        clock = f"T{sign} {tt // 3600:02d}:{tt % 3600 // 60:02d}:{tt % 60:02d}"
        d.text((W / 2, y0 + 24), clock, fill=WHITE, font=font(30, True), anchor="mm")
        d.text((W / 2, y0 + 50), rk.name.upper(), fill=DIM, font=font(12, True), anchor="mm")
        tl_x0, tl_x1 = 450, W - 450
        ty = y0 + 96
        ev = [e for e in self.ev if e.key not in ("impact",)]
        span = max(e.t for e in ev) * 1.04 + 1
        d.line([(tl_x0, ty), (tl_x1, ty)], fill=(90, 98, 120), width=2)
        xn = tl_x0 + (tl_x1 - tl_x0) * min(1, t / span)
        d.line([(tl_x0, ty), (xn, ty)], fill=WHITE, width=3)
        last_lx = -999
        for j, e in enumerate(ev):
            ex = tl_x0 + (tl_x1 - tl_x0) * e.t / span
            done = t >= e.t
            rr = 5 if done else 4
            d.ellipse([ex - rr, ty - rr, ex + rr, ty + rr], fill=WHITE if done else (20, 24, 36), outline=WHITE if done else (130, 138, 160), width=2)
            if ex - last_lx > 46:
                lab = SHORT.get(e.key[:3] if e.key[:3] in ("cut", "ign", "sep") else e.key, e.label)
                if e.key.startswith(("cut", "ign")):
                    lab = e.label if len(e.label) <= 12 else e.label.replace("Stage ", "S").replace(" ignition", " IGN").replace(" cutoff", " CUT").replace("Second stage ignition", "SES")
                up_ = j % 2 == 0
                d.text((ex, ty + (-12 if up_ else 13)), lab.upper(), fill=WHITE if done else DIM, font=font(9, True), anchor="mb" if up_ else "mt")
                last_lx = ex
        # current status line
        status = next((e.label for e in reversed(ev) if e.t <= t), "")
        lostnow = self.lost_t is not None and t >= self.lost_t
        d.text((W / 2, y0 + 140), status.upper(), fill=(255, 110, 90) if lostnow or "fail" in status.lower() else ORANGE, font=font(12, True), anchor="mm")

    def _engine_cam(self, img, t, anim, T):
        cw, ch = 300, 170
        x0, y0 = W - cw - 20, H - BAND - ch - 22
        cam = Image.new("RGB", (cw, ch), (10, 12, 18))
        d = ImageDraw.Draw(cam)
        si = min(self.stage_index(t), len(self.rocket.stages) - 1)
        st = self.rocket.stages[si]
        key = st.engines[-1][0] if si > 0 else st.engines[0][0]
        eng = E[key]
        n = min(3, sum(c for _, c in st.engines))
        vac = 1 - T["p"]
        # background: dark sky/earth
        top = (6, 8, 14) if T["alt"] > 50_000 else lerpc((60, 110, 180), (6, 8, 14), T["alt"] / 50_000)
        for yy in range(ch):
            d.line([(0, yy), (cw, yy)], fill=lerpc(top, (0, 0, 0), yy / ch))
        flame = Image.new("RGB", (cw // 2, ch // 2), (0, 0, 0))
        fd = ImageDraw.Draw(flame)
        rnd = random.Random(int(anim * 50))
        bell_w = 70 if n == 1 else 52
        xs = [cw / 2] if n == 1 else [cw / 2 + (i - (n - 1) / 2) * (bell_w + 14) for i in range(n)]
        outer, inner = PLUME.get(eng.fuel, PLUME["kerolox"])
        firing = T["firing"]
        for x in xs:
            if firing:
                ln = (95 + 30 * rnd.random()) * (1 + 0.6 * vac)
                ww = bell_w * (0.5 + 1.6 * vac) * (0.95 + 0.1 * rnd.random())
                fy = 62
                fd.polygon([((x - bell_w * 0.42) / 2, fy / 2), ((x + bell_w * 0.42) / 2, fy / 2), ((x + ww) / 2, (fy + ln) / 2), ((x - ww) / 2, (fy + ln) / 2)], fill=shade(outer, 0.8))
                fd.polygon([((x - bell_w * 0.3) / 2, fy / 2), ((x + bell_w * 0.3) / 2, fy / 2), ((x + ww * 0.35) / 2, (fy + ln * 0.7) / 2), ((x - ww * 0.35) / 2, (fy + ln * 0.7) / 2)], fill=inner)
                if vac < 0.6:
                    for k in range(3):
                        yy = (fy + 18 + k * 20) / 2
                        s_ = (bell_w * 0.18 * (1 - k * 0.2)) / 2
                        fd.polygon([(x / 2, yy - s_), (x / 2 + s_ * 0.7, yy), (x / 2, yy + s_), (x / 2 - s_ * 0.7, yy)], fill=(255, 255, 255))
        flame = flame.filter(ImageFilter.GaussianBlur(2.5)).resize((cw, ch), Image.BILINEAR)
        cam = ImageChops.add(cam, flame)
        d = ImageDraw.Draw(cam)
        for x in xs:  # nozzle bells (glowing rim when hot)
            hot = firing and eng.fuel in ("hydrolox", "methalox", "kerolox")
            d.polygon([(x - bell_w * 0.22, 8), (x + bell_w * 0.22, 8), (x + bell_w * 0.45, 62), (x - bell_w * 0.45, 62)], fill=(70, 70, 76))
            d.polygon([(x - bell_w * 0.22, 8), (x - bell_w * 0.05, 8), (x - bell_w * 0.2, 62), (x - bell_w * 0.45, 62)], fill=(105, 105, 112))
            if hot:
                d.line([(x - bell_w * 0.45, 61), (x + bell_w * 0.45, 61)], fill=(255, 150, 60), width=3)
            d.rectangle([x - bell_w * 0.12, 0, x + bell_w * 0.12, 8], fill=(55, 55, 60))
        d.rectangle([0, ch - 22, cw, ch], fill=(0, 0, 0))
        d.rectangle([0, 0, cw - 1, ch - 1], outline=(120, 128, 150), width=1)
        d.text((8, ch - 6), f"ENGINE CAM · {eng.name.upper()}", fill=WHITE, font=font(10, True), anchor="ld")
        if not firing:
            d.text((cw / 2, ch - 34), "ENGINES OFF", fill=DIM, font=font(12, True), anchor="mm")
        img.paste(cam, (x0, y0))

    def _minimap(self, img, t):
        mw, mh = 230, 150
        x0, y0 = W - mw - 20, 20
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle([x0, y0, x0 + mw, y0 + mh], 8, fill=(4, 6, 12, 170))
        pts = [(s.downrange, s.alt) for s in self.S if s.t <= max(t, 0.1)]
        all_pts = [(s.downrange, s.alt) for s in self.S if s.t <= (self.r.orbit_t or self.S[-1].t) * 1.15]
        maxd = max(1.0, max(p[0] for p in all_pts))
        maxa = max(1.0, max(p[1] for p in all_pts))
        def sc(p):
            return (x0 + 14 + (mw - 28) * p[0] / maxd, y0 + mh - 18 - (mh - 44) * p[1] / maxa)
        d.line([(x0 + 10, y0 + mh - 18), (x0 + mw - 10, y0 + mh - 18)], fill=(60, 120, 200), width=2)
        if len(all_pts) > 1:
            d.line([sc(p) for p in all_pts], fill=(110, 118, 140), width=1)
        if len(pts) > 1:
            d.line([sc(p) for p in pts], fill=WHITE, width=2)
            cx, cy = sc(pts[-1])
            d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=ORANGE)
        d.text((x0 + 10, y0 + 8), "TRAJECTORY", fill=DIM, font=font(10, True))
        T = self.tele(t)
        d.text((x0 + mw - 10, y0 + 8), f"{T['down']/1000:,.0f} KM DOWNRANGE", fill=DIM, font=font(10, True), anchor="ra")


SHORT = {"liftoff": "Liftoff", "maxq": "Max-Q", "bsep": "Booster sep", "fairing": "Fairing", "orbit": "Orbit",
         "sep": "Stage sep", "lost": "Lost", "noign": "No ignition", "splash": "Splashdown"}
