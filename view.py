"""Pillow drawing for Creature Lab: the world, the brain diagram, the progress chart and the editor."""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sim import ground

BG_TOP = (14, 18, 34)
BG_BOT = (30, 38, 66)
GROUND = (36, 44, 70)
GROUND_TOP = (110, 230, 170)
INK = (236, 240, 252)
MUTED = (140, 152, 186)
POS = (255, 150, 60)
NEG = (80, 170, 255)

_fonts = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _fonts:
        f = None
        for n in (["seguisb.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]):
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
        _fonts[key] = f
    return _fonts[key]


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


_bg_cache = {}


def background(w, h):
    if (w, h) not in _bg_cache:
        col = Image.new("RGB", (1, 64))
        for i in range(64):
            col.putpixel((0, i), mix(BG_TOP, BG_BOT, i / 63))
        _bg_cache[(w, h)] = col.resize((w, h))
    return _bg_cache[(w, h)].copy()


SKY_TOP = (126, 186, 236)
SKY_BOT = (238, 244, 236)
HILL_FAR = (168, 205, 196)
HILL_NEAR = (126, 178, 150)
TILE_A = (112, 182, 96)
TILE_B = (98, 166, 84)
DIRT = (118, 92, 66)
DIRT_DARK = (92, 70, 50)
BONE = (34, 40, 62)
PULL = (255, 112, 52)     # muscle pulling in
PUSH = (40, 190, 205)     # muscle pushing out
MUSCLE_REST = (238, 150, 160)
SS = 3                    # supersampling for smooth creature lines

_day_cache = {}


def _day_background(w, h):
    if (w, h) not in _day_cache:
        col = Image.new("RGB", (1, 64))
        for i in range(64):
            col.putpixel((0, i), mix(SKY_TOP, SKY_BOT, (i / 63) ** 1.2))
        _day_cache[(w, h)] = col.resize((w, h))
    return _day_cache[(w, h)].copy()


def auto_scale(body, w, h):
    xs = [p[0] for p in body.nodes]
    ys = [p[1] for p in body.nodes]
    bw = max(0.4, max(xs) - min(xs))
    bh = max(0.4, max(ys) - min(ys))
    return float(min(330, max(140, min(0.34 * w / bw, 0.40 * h / bh))))


def _cloud(d, x, y, s, a=210):
    for dx, dy, r in ((0, 0, 1.0), (0.8, 0.15, 0.75), (-0.8, 0.2, 0.7), (0.35, -0.35, 0.7)):
        d.ellipse([x + (dx - r) * s, y + (dy - r * 0.6) * s, x + (dx + r) * s, y + (dy + r * 0.6) * s], fill=(255, 255, 255, a))


def draw_world(w, h, body, challenge, frame, cam_x, cam_y=0.0, scale=None, best_record=None, gen=0, title="",
               dist_now=None, best_ever=None, trail=None, footprints=None, ghosts=3, method=""):
    """Bright, readable view. frame: (t, positions[k, N, 2], muscle_out[k, M], hidden, inputs); index 0 is in focus.
    trail: recent positions of the focus creature (oldest first). footprints: [(x, y, age_seconds)]."""
    scale = scale or auto_scale(body, w, h)
    img = _day_background(w, h)
    d = ImageDraw.Draw(img, "RGBA")
    gy = h * 0.80

    def sx(x):
        return w / 2 + (x - cam_x) * scale

    def sy(y):
        return gy - (y - cam_y) * scale

    # sun, clouds and two layers of hills (parallax)
    d.ellipse([w * 0.82 - 34, 40, w * 0.82 + 34, 108], fill=(255, 236, 170, 230))
    for i in range(-1, 6):
        cx = ((i * 330 - cam_x * scale * 0.08) % (w + 400)) - 200
        _cloud(d, cx, 70 + (i % 3) * 38, 34 + (i % 2) * 14)
    for layer, (col, k, hh, period) in enumerate(((HILL_FAR, 0.18, 120, 520), (HILL_NEAR, 0.4, 80, 360))):
        pts = []
        for X in range(-20, w + 40, 20):
            wx = X + cam_x * scale * k
            yy = gy - 30 - hh * (0.55 + 0.45 * math.sin(wx / period * 2 * math.pi + layer)) + cam_y * scale * k
            pts.append((X, yy))
        d.polygon(pts + [(w + 40, h), (-20, h)], fill=col)

    # ground: alternating half-metre tiles so speed is easy to read
    x_lo = cam_x - w / 2 / scale - 1
    x_hi = cam_x + w / 2 / scale + 1
    xs = np.linspace(x_lo, x_hi, 300)
    gys = ground(xs, challenge)
    surf = [(sx(x), sy(y)) for x, y in zip(xs, gys)]
    d.polygon(surf + [(w + 10, h + 10), (-10, h + 10)], fill=DIRT)
    band = max(14, scale * 0.12)
    t0 = math.floor(x_lo * 2) / 2
    tx = t0
    while tx < x_hi:
        seg = np.linspace(tx, tx + 0.5, 8)
        g = ground(seg, challenge)
        top = [(sx(a), sy(b)) for a, b in zip(seg, g)]
        bottom = [(sx(a), sy(b) + band) for a, b in reversed(list(zip(seg, g)))]
        d.polygon(top + bottom, fill=TILE_A if int(round(tx * 2)) % 2 == 0 else TILE_B)
        tx += 0.5
    # dirt specks
    for k in range(int(x_lo * 3), int(x_hi * 3) + 1):
        xx = k / 3
        jitter = ((k * 7919) % 13) / 13
        X = sx(xx + jitter * 0.2)
        Y = sy(float(ground(np.array([xx]), challenge)[0])) + band + 10 + jitter * 30
        if Y < h:
            d.ellipse([X - 2, Y - 2, X + 2, Y + 2], fill=DIRT_DARK)
    d.line(surf, fill=(84, 150, 70), width=3)
    # hurdles drawn as striped barriers
    if challenge == "Hurdles":
        k0 = max(0, int((x_lo - 2.5) // 2.5))
        for k in range(k0, int((x_hi - 2.5) // 2.5) + 2):
            hx = 2.5 + 2.5 * k
            if hx < 2.4:
                continue
            X0, X1 = sx(hx), sx(hx + 0.25)
            Y0, Y1 = sy(0.18), sy(0.0)
            d.rectangle([X0, Y0, X1, Y1], fill=(250, 250, 250), outline=(60, 60, 70), width=2)
            n = 4
            for j in range(n):
                if j % 2 == 0:
                    d.rectangle([X0, Y0 + (Y1 - Y0) * j / n, X1, Y0 + (Y1 - Y0) * (j + 1) / n], fill=(226, 64, 64))
    # distance signs every metre (big every 5)
    for m in range(int(math.floor(x_lo)), int(x_hi) + 1):
        X = sx(m)
        Y = sy(float(ground(np.array([m]), challenge)[0]))
        if m % 5 == 0:
            d.line([(X, Y), (X, Y - 54)], fill=(90, 70, 50), width=4)
            d.rounded_rectangle([X - 30, Y - 80, X + 30, Y - 52], 6, fill=(255, 250, 236), outline=(90, 70, 50), width=2)
            d.text((X, Y - 66), f"{m} m", fill=(70, 54, 40), font=font(15, True), anchor="mm")
        else:
            d.line([(X, Y + 2), (X, Y + band - 2)], fill=(255, 255, 255, 150), width=2)
            d.text((X + 4, Y + band + 4), f"{m}", fill=(232, 214, 190), font=font(11, True))
    # start line and record flag
    d.line([(sx(0), sy(0)), (sx(0), sy(0) - 3.0 * scale)], fill=(255, 255, 255, 140), width=3)
    if best_record is not None and challenge != "High jump":
        fx = sx(best_record)
        fy = sy(float(ground(np.array([best_record]), challenge)[0]))
        d.line([(fx, fy), (fx, fy - 120)], fill=(70, 54, 40), width=3)
        d.polygon([(fx, fy - 120), (fx + 46, fy - 106), (fx, fy - 92)], fill=(255, 196, 40), outline=(160, 110, 20))
        d.text((fx + 8, fy - 136), f"Record {best_record:.1f} m", fill=(70, 54, 40), font=font(13, True))
    if best_record is not None and challenge == "High jump":
        yy = sy(best_record + 0.35)
        for X in range(0, w, 24):
            d.line([(X, yy), (X + 12, yy)], fill=(255, 160, 40), width=2)
        d.text((12, yy - 6), f"Record {best_record:.2f} m", fill=(150, 90, 20), font=font(13, True), anchor="ls")
    if frame is None:
        return img
    t, P, out, hid, inp = frame
    col = hexc(body.color)
    # footprints (fade with age)
    for (fx_, fy_, age) in footprints or []:
        a = int(170 * max(0.0, 1 - age / 3.0))
        if a <= 0:
            continue
        X, Y = sx(fx_), sy(fy_)
        d.ellipse([X - 8, Y - 3, X + 8, Y + 4], fill=(46, 84, 40, a))
    # shadow
    focus = P[0]
    cx = float(focus[:, 0].mean())
    lo, hi = float(focus[:, 0].min()), float(focus[:, 0].max())
    gl = float(ground(np.array([cx]), challenge)[0])
    lift = max(0.0, float(focus[:, 1].min()) - gl)
    sh_a = int(90 * max(0.2, 1 - lift * 1.5))
    d.ellipse([sx(lo) - 10, sy(gl) - 6, sx(hi) + 10, sy(gl) + 6], fill=(30, 50, 30, sh_a))
    # rival ghosts: faint silhouettes
    for k in range(min(ghosts, P.shape[0] - 1), 0, -1):
        hull = _hull(P[k])
        if len(hull) >= 3:
            d.polygon([(sx(x), sy(y)) for x, y in hull], fill=(255, 255, 255, 42), outline=(255, 255, 255, 110))
    # trails of the feet (lowest joints) over the last moment
    if trail:
        feet = np.argsort(np.array(body.nodes)[:, 1])[: max(2, len(body.nodes) // 2)]
        for n in feet:
            pts = [(sx(p[n, 0]), sy(p[n, 1])) for p in trail]
            for a_i in range(1, len(pts)):
                a = int(200 * a_i / len(pts))
                d.line([pts[a_i - 1], pts[a_i]], fill=(255, 255, 255, a), width=5)
                d.line([pts[a_i - 1], pts[a_i]], fill=mix(col, (30, 30, 50), 0.45) + (a,), width=2)
    _creature_hq(img, body, focus, out[0], sx, sy, col, challenge, scale, t)
    # HUD card
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([16, 16, 352, 112], 14, fill=(255, 255, 255, 225), outline=(255, 255, 255, 255))
    d.text((32, 26), f"GENERATION {gen}" if method != "Deep learning" else f"LEARNING ROUND {gen}", fill=(28, 34, 56), font=font(20, True))
    d.text((32, 54), title, fill=(96, 106, 132), font=font(13))
    if dist_now is not None:
        unit = "m high" if challenge == "High jump" else "m"
        d.text((32, 78), f"{dist_now:5.2f} {unit}", fill=(214, 96, 20), font=font(20, True))
    if best_ever is not None:
        d.text((338, 86), f"best ever {best_ever:.2f}", fill=(96, 106, 132), font=font(12, True), anchor="ra")
    d.rounded_rectangle([w - 104, 16, w - 16, 48], 12, fill=(255, 255, 255, 225))
    d.text((w - 60, 32), f"{t:4.1f} s", fill=(28, 34, 56), font=font(15, True), anchor="mm")
    # muscle activity strip + legend
    M = len(out[0])
    bx0, by0 = 16, h - 46
    bw_ = min(22, (w * 0.42) / max(1, M))
    d.rounded_rectangle([bx0, by0 - 26, bx0 + 20 + M * (bw_ + 4) + 6, h - 12], 12, fill=(255, 255, 255, 215))
    d.text((bx0 + 12, by0 - 19), "MUSCLES", fill=(96, 106, 132), font=font(10, True))
    for m in range(M):
        v = float(out[0][m])
        X = bx0 + 12 + m * (bw_ + 4)
        mid = by0 + 8
        d.rectangle([X, by0 - 4, X + bw_, by0 + 20], fill=(232, 236, 242))
        if v < 0:
            d.rectangle([X, mid, X + bw_, mid + (-v) * 12], fill=PULL)
        else:
            d.rectangle([X, mid - v * 12, X + bw_, mid], fill=PUSH)
        d.text((X + bw_ / 2, by0 + 28 - 2), str(m + 1), fill=(120, 128, 150), font=font(9, True), anchor="mt") if False else None
    lx = w - 330
    d.rounded_rectangle([lx, h - 44, w - 16, h - 12], 12, fill=(255, 255, 255, 215))
    items = [(PULL, "pulling in"), (PUSH, "pushing out"), ((120, 230, 120), "foot down")]
    for i_, (c, lab) in enumerate(items):
        X = lx + 16 + i_ * 104
        d.ellipse([X, h - 34, X + 12, h - 22], fill=c, outline=(40, 40, 60))
        d.text((X + 18, h - 28), lab, fill=(60, 66, 90), font=font(12, True), anchor="lm")
    return img


def _hull(p):
    pts = sorted(set((round(float(x), 4), round(float(y), 4)) for x, y in p))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for q in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return lower[:-1] + upper[:-1]


def _capsule(d, a, b, width, fill):
    d.line([a, b], fill=fill, width=int(width))
    r = width / 2
    for (x, y) in (a, b):
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def _creature_hq(img, body, p, out, sx, sy, col, challenge, scale, t):
    """Draw the focus creature supersampled for smooth edges, then paste it in."""
    X = np.array([sx(x) for x in p[:, 0]])
    Y = np.array([sy(y) for y in p[:, 1]])
    pad = 40
    x0, y0 = int(X.min() - pad), int(Y.min() - pad)
    x1, y1 = int(X.max() + pad), int(Y.max() + pad)
    W_, H_ = max(2, x1 - x0), max(2, y1 - y0)
    lay = Image.new("RGBA", (W_ * SS, H_ * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, "RGBA")

    def q(i):
        return ((X[i] - x0) * SS, (Y[i] - y0) * SS)
    u = scale / 200 * SS            # size unit
    # body fill
    hull = _hull(np.stack([X, Y], 1))
    if len(hull) >= 3:
        d.polygon([((hx - x0) * SS, (hy - y0) * SS) for hx, hy in hull], fill=col + (95,), outline=mix(col, BONE, 0.4) + (200,))
    # muscles: thick and warm when pulling in, thin and cool when pushing out
    for m, (i, j) in enumerate(body.muscles):
        v = float(out[m])
        c = mix(PULL, MUSCLE_REST, v + 1) if v < 0 else mix(MUSCLE_REST, PUSH, v)
        wdt = (9 - 4 * v) * u
        _capsule(d, q(i), q(j), wdt + 3 * u, mix(c, (20, 20, 30), 0.35) + (255,))
        _capsule(d, q(i), q(j), wdt, c + (255,))
        if v < -0.4:   # strong pull: a bright core
            _capsule(d, q(i), q(j), wdt * 0.35, (255, 236, 200, 255))
    # bones: dark rounded rods
    for (i, j) in body.bones:
        _capsule(d, q(i), q(j), 10 * u, BONE + (255,))
        _capsule(d, q(i), q(j), 4 * u, (92, 104, 140, 255))
    # joints
    for n in range(len(X)):
        gx = float(ground(np.array([p[n, 0]]), challenge)[0])
        touching = p[n, 1] <= gx + 0.025
        r = 8.5 * u
        cx, cy = q(n)
        if touching:
            d.ellipse([cx - r * 1.9, cy - r * 1.9, cx + r * 1.9, cy + r * 1.9], fill=(140, 255, 140, 90))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(130, 236, 130) if touching else (255, 255, 255), outline=BONE, width=int(3 * u))
    # face on the highest joint, looking the way it moves
    top = int(np.argmax(p[:, 1] + 0.15 * p[:, 0]))      # high and towards the front
    cx, cy = q(top)
    er = 11 * u
    ex, ey = cx + er * 0.6, cy - er * 1.5
    d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 255, 255), outline=BONE, width=int(3 * u))
    blink = (t % 3.1) < 0.12
    if blink:
        d.line([(ex - er * 0.8, ey), (ex + er * 0.8, ey)], fill=BONE, width=int(3 * u))
    else:
        d.ellipse([ex - er * 0.15, ey - er * 0.45, ex + er * 0.6, ey + er * 0.3], fill=BONE)
        d.ellipse([ex + er * 0.05, ey - er * 0.35, ex + er * 0.3, ey - er * 0.1], fill=(255, 255, 255))
    lay = lay.resize((W_, H_), Image.LANCZOS)
    img.paste(lay, (x0, y0), lay)
    # dust puffs at feet that are touching while moving
    d2 = ImageDraw.Draw(img, "RGBA")
    for n in range(len(X)):
        gx = float(ground(np.array([p[n, 0]]), challenge)[0])
        if p[n, 1] <= gx + 0.02:
            ph = (t * 6 + n) % 1.0
            r = 4 + ph * 10
            d2.ellipse([X[n] - r - 6, Y[n] - r * 0.6, X[n] - 6 + r, Y[n] + r * 0.2], fill=(200, 180, 140, int(110 * (1 - ph))))


def draw_world_dark(*a, **k):
    return draw_world(*a, **k)


def input_labels(body, eyes=True, memory_moves=0):
    n = len(body.nodes)
    out = [f"touch {i+1}" for i in range(n)] + [f"x {i+1}" for i in range(n)] + [f"y {i+1}" for i in range(n)] + \
        ["speed x", "speed y", "tilt sin", "tilt cos", "clock 1", "clock 1'", "clock 2", "clock 2'", "height"]
    if eyes:
        out += ["eye 0.3 m", "eye 0.6 m", "eye 1.0 m", "eye 1.5 m", "eye 2.2 m"]
    out += [f"last move {i+1}" for i in range(memory_moves)]
    return out


def draw_brain(w, h, labels, layers, frame=None, title="BRAIN OF THE CREATURE IN FOCUS", note=""):
    """layers: weight matrices [in→h1, h1→h2, ..., →muscles]. frame gives live activations."""
    img = Image.new("RGB", (w, h), (12, 16, 30))
    d = ImageDraw.Draw(img, "RGBA")
    d.text((14, 10), title, fill=MUTED, font=font(12, True))
    if note:
        d.text((w - 14, 10), note, fill=(255, 200, 110), font=font(11, True), anchor="ra")
    if not layers:
        d.text((w / 2, h / 2), "Train a generation to grow a brain", fill=MUTED, font=font(13), anchor="mm")
        return img
    sizes = [layers[0].shape[0]] + [W.shape[1] for W in layers]
    ncol = len(sizes)
    top, bot = 48, h - 12
    xs = [74 + (w - 74 - 84) * c / (ncol - 1) for c in range(ncol)]
    MAXN = 22   # draw at most this many neurons per hidden column

    def shown(n, col):
        if col == 0 or col == ncol - 1 or n <= MAXN:
            return list(range(n))
        return [int(i * (n - 1) / (MAXN - 1)) for i in range(MAXN)]

    cols_idx = [shown(n, c) for c, n in enumerate(sizes)]

    def ys(k):
        return [(top + bot) / 2] if k == 1 else [top + (bot - top) * i / (k - 1) for i in range(k)]
    cy = [ys(len(ci)) for ci in cols_idx]
    acts = [None] * ncol
    if frame is not None:
        acts[0] = np.asarray(frame[4][0])
        for li, hl in enumerate(frame[3]):
            acts[li + 1] = np.asarray(hl[0])
        acts[-1] = np.asarray(frame[2][0])
    for li, W in enumerate(layers):
        mx = np.abs(W).max() + 1e-9
        src, dst = cols_idx[li], cols_idx[li + 1]
        thresh = 0.3 if len(src) * len(dst) > 300 else 0.15
        for a_i, a in enumerate(src):
            act = 1.0 if acts[li] is None else min(1.0, abs(float(acts[li][a])) + 0.15)
            for b_i, b in enumerate(dst):
                wt = W[a, b]
                if abs(wt) < mx * thresh:
                    continue
                c = (POS if wt > 0 else NEG) + (int(200 * abs(wt) / mx * act),)
                d.line([(xs[li], cy[li][a_i]), (xs[li + 1], cy[li + 1][b_i])], fill=c, width=1 if li == 0 else 2)
    names = ["SENSES"] + ["THINKING"] * (ncol - 2) + ["MUSCLES"]
    for c in range(ncol):
        d.text((xs[c], 32), names[c] if (c == 0 or c == ncol - 1 or c == 1) else "", fill=MUTED, font=font(10, True), anchor="mm")
        k = len(cols_idx[c])
        r = 9 if c == ncol - 1 else (max(2.5, min(6, (bot - top) / k / 2.6)) if c == 0 else 6)
        for i_, n in enumerate(cols_idx[c]):
            y = cy[c][i_]
            v = 0.0 if acts[c] is None else float(np.clip(acts[c][n], -1, 1))
            if c == ncol - 1:
                fill = mix((255, 90, 80), (90, 170, 255), (v + 1) / 2)
            else:
                fill = mix((40, 46, 70), POS if v > 0 else NEG, abs(v))
            d.ellipse([xs[c] - r, y - r, xs[c] + r, y + r], fill=fill, outline=(110, 120, 160))
            if c == 0 and k <= 46 and (k <= 26 or i_ % 2 == 0) and n < len(labels):
                d.text((xs[c] - 9, y), labels[n], fill=MUTED, font=font(9), anchor="rm")
            if c == ncol - 1:
                d.text((xs[c] + 14, y), f"muscle {n+1}", fill=MUTED, font=font(10), anchor="lm")
    hid = sizes[1:-1]
    d.text((w / 2, h - 2), f"{sizes[0]} senses → " + " → ".join(f"{x} neurons" for x in hid) + f" → {sizes[-1]} muscles",
           fill=MUTED, font=font(10), anchor="mb")
    return img


def draw_chart(w, h, history, challenge):
    img = Image.new("RGB", (w, h), (12, 16, 30))
    d = ImageDraw.Draw(img, "RGBA")
    unit = "m high" if challenge == "High jump" else "m"
    d.text((14, 10), "PROGRESS", fill=MUTED, font=font(12, True))
    if not history:
        d.text((w / 2, h / 2), "No generations yet", fill=MUTED, font=font(13), anchor="mm")
        return img
    best = [x[0] for x in history]
    avg = [x[1] for x in history]
    lo = min(0.0, min(avg))
    hi = max(best) * 1.1 + 1e-6
    x0, x1, y0, y1 = 46, w - 14, h - 26, 34
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        y = y0 + (y1 - y0) * k / 4
        d.line([(x0, y), (x1, y)], fill=(40, 48, 76))
        d.text((x0 - 6, y), f"{v:.1f}", fill=MUTED, font=font(10), anchor="rm")
    n = len(history)

    def pt(i, v):
        return (x0 + (x1 - x0) * (i / max(1, n - 1)), y0 + (y1 - y0) * (v - lo) / (hi - lo))
    if n > 1:
        d.line([pt(i, v) for i, v in enumerate(avg)], fill=(120, 140, 200), width=2)
        d.line([pt(i, v) for i, v in enumerate(best)], fill=(255, 190, 80), width=3)
    d.text((x1, 10), f"best {best[-1]:.2f} {unit}   ·   average {avg[-1]:.2f}", fill=(255, 200, 100), font=font(12, True), anchor="ra")
    d.text(((x0 + x1) / 2, h - 6), f"generation 1 → {n}", fill=MUTED, font=font(10), anchor="mb")
    return img


def draw_editor(w, h, body, hover=None, sel=None, mode="node", scale=200):
    img = background(w, h)
    d = ImageDraw.Draw(img, "RGBA")
    gy = h * 0.82
    ox = w * 0.3
    for gx in range(-2, 12):
        X = ox + gx * scale * 0.25
        d.line([(X, 0), (X, gy)], fill=(40, 50, 84))
    for gyy in range(0, 12):
        Y = gy - gyy * scale * 0.25
        d.line([(0, Y), (w, Y)], fill=(40, 50, 84))
    d.rectangle([0, gy, w, h], fill=GROUND)
    d.line([(0, gy), (w, gy)], fill=GROUND_TOP, width=3)

    def sp(p):
        return ox + p[0] * scale, gy - p[1] * scale
    for (i, j) in body.bones:
        d.line([sp(body.nodes[i]), sp(body.nodes[j])], fill=(225, 230, 245), width=7)
    for (i, j) in body.muscles:
        d.line([sp(body.nodes[i]), sp(body.nodes[j])], fill=(255, 100, 90), width=5)
    for n, p in enumerate(body.nodes):
        x, y = sp(p)
        r = 11
        c = hexc(body.color)
        if n == sel:
            d.ellipse([x - r - 5, y - r - 5, x + r + 5, y + r + 5], outline=(255, 220, 120), width=3)
        if n == hover:
            c = (255, 255, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c, outline=(10, 12, 24), width=2)
        d.text((x, y), str(n + 1), fill=(10, 12, 24), font=font(11, True), anchor="mm")
    tips = {"node": "Click empty space to add a joint. Drag a joint to move it. Right-click a joint to delete it.",
            "bone": "Click one joint, then another, to connect them with a bone (grey).",
            "muscle": "Click one joint, then another, to connect them with a muscle (red)."}
    d.rounded_rectangle([14, 14, w - 14, 50], 8, fill=(8, 10, 22, 200))
    d.text((28, 32), tips[mode], fill=INK, font=font(14), anchor="lm")
    d.text((w - 24, h - 14), f"{len(body.nodes)} joints · {len(body.bones)} bones · {len(body.muscles)} muscles",
           fill=MUTED, font=font(13, True), anchor="rb")
    return img


def editor_to_world(w, h, x, y, scale=200):
    gy = h * 0.82
    ox = w * 0.3
    return (round((x - ox) / scale, 3), round(max(0.0, (gy - y) / scale), 3))
