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


def draw_world(w, h, body, challenge, frame, cam_x, best_record=None, scale=150, gen=0, title="", dist_now=None, best_ever=None):
    """frame: (t, positions[k, N, 2], muscle_out[k, M], hidden, inputs). Index 0 is the creature in focus."""
    img = background(w, h)
    d = ImageDraw.Draw(img, "RGBA")
    gy = h * 0.78

    def sx(x):
        return w / 2 + (x - cam_x) * scale

    def sy(y):
        return gy - y * scale

    # far-off parallax hills
    for i in range(-2, 12):
        bx = ((i * 380) - cam_x * scale * 0.25) % (w + 760) - 380
        d.ellipse([bx, gy - 150, bx + 520, gy + 150], fill=(24, 30, 54))
    # terrain
    xs = np.linspace(cam_x - w / 2 / scale - 1, cam_x + w / 2 / scale + 1, 400)
    ys = ground(xs, challenge)
    poly = [(sx(x), sy(y)) for x, y in zip(xs, ys)] + [(w + 10, h + 10), (-10, h + 10)]
    d.polygon(poly, fill=GROUND)
    d.line([(sx(x), sy(y)) for x, y in zip(xs, ys)], fill=GROUND_TOP, width=3)
    # metre markers
    m0 = int(math.floor(xs[0]))
    for m in range(m0, int(xs[-1]) + 1):
        X = sx(m)
        gyy = sy(float(ground(np.array([m]), challenge)[0]))
        big = m % 5 == 0
        d.line([(X, gyy), (X, gyy + (16 if big else 8))], fill=MUTED, width=2 if big else 1)
        if big:
            d.text((X, gyy + 20), f"{m} m", fill=MUTED, font=font(13, True), anchor="mt")
    # start line and record flag
    d.line([(sx(0), sy(0) - 220), (sx(0), sy(0))], fill=(255, 255, 255, 60), width=2)
    if best_record is not None and challenge != "High jump":
        fx = sx(best_record)
        fy = sy(float(ground(np.array([best_record]), challenge)[0]))
        d.line([(fx, fy), (fx, fy - 90)], fill=(255, 210, 80), width=2)
        d.polygon([(fx, fy - 90), (fx + 34, fy - 80), (fx, fy - 70)], fill=(255, 210, 80))
        d.text((fx + 6, fy - 112), f"Record {best_record:.1f} m", fill=(255, 220, 120), font=font(12, True))
    if best_record is not None and challenge == "High jump":
        yy = sy(best_record + 0.4)
        d.line([(0, yy), (w, yy)], fill=(255, 210, 80, 110), width=1)
    if frame is None:
        return img
    t, P, out, hid, inp = frame
    col = hexc(body.color)
    # ghosts first
    for k in range(P.shape[0] - 1, 0, -1):
        _creature(d, body, P[k], out[k], sx, sy, col, ghost=True)
    _creature(d, body, P[0], out[0], sx, sy, col, ghost=False, challenge=challenge)
    # HUD
    d.rounded_rectangle([14, 14, 330, 104], 10, fill=(8, 10, 22, 200))
    d.text((28, 22), f"GENERATION {gen}", fill=INK, font=font(20, True))
    d.text((28, 50), title, fill=MUTED, font=font(13))
    if dist_now is not None:
        unit = "m high" if challenge == "High jump" else "m"
        d.text((28, 72), f"This run: {dist_now:5.2f} {unit}", fill=(255, 210, 120), font=font(14, True))
    if best_ever is not None:
        d.text((322, 72), f"Best ever {best_ever:.2f}", fill=MUTED, font=font(12, True), anchor="ra")
    d.text((w - 18, 18), f"t = {t:4.1f} s", fill=MUTED, font=font(14, True), anchor="ra")
    return img


def _creature(d, body, p, out, sx, sy, col, ghost=False, challenge="Run"):
    a = 55 if ghost else 255
    for (i, j) in body.bones:
        d.line([(sx(p[i, 0]), sy(p[i, 1])), (sx(p[j, 0]), sy(p[j, 1]))], fill=(225, 230, 245, a), width=3 if ghost else 7)
    for m, (i, j) in enumerate(body.muscles):
        v = float(out[m])
        c = mix((255, 90, 80), (90, 170, 255), (v + 1) / 2)   # red = pulling in, blue = pushing out
        d.line([(sx(p[i, 0]), sy(p[i, 1])), (sx(p[j, 0]), sy(p[j, 1]))], fill=c + (a // 2 if ghost else 230,), width=2 if ghost else 5)
    for n in range(p.shape[0]):
        x, y = sx(p[n, 0]), sy(p[n, 1])
        r = 4 if ghost else 9
        touching = p[n, 1] <= float(ground(np.array([p[n, 0]]), challenge)[0]) + 0.025
        fill = (col + (a,)) if not touching or ghost else (120, 255, 170, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill, outline=(10, 12, 24, a), width=2 if not ghost else 1)
    if not ghost:
        # eye on the highest node, for character
        top = int(np.argmax(p[:, 1]))
        x, y = sx(p[top, 0]), sy(p[top, 1])
        d.ellipse([x - 4, y - 5, x + 4, y + 3], fill=(255, 255, 255))
        d.ellipse([x - 1, y - 3, x + 3, y + 1], fill=(10, 12, 24))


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
