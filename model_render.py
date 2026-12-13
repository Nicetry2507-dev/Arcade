"""Animated side view for model / high-power flights (Pillow only)."""
import bisect
import math
import random

from PIL import Image, ImageDraw, ImageFilter

from render import font, hexc, shade, lerpc

MW, MH = 960, 600
WHITE = (255, 255, 255)
INK = (20, 28, 44)
MUTED = (80, 92, 118)


class ModelRenderer:
    def __init__(self, kit, motor, res):
        self.kit, self.motor, self.r = kit, motor, res
        xs, ys = res.x, res.y
        self.xmin, self.xmax = min(xs + [0]), max(xs + [0])
        self.ymax = max(ys + [1])
        padx = max(30.0, (self.xmax - self.xmin) * 0.08)
        self.xmin -= padx
        self.xmax += padx
        top = self.ymax * 1.15 + 5
        sx = (MW - 150) / max(1.0, self.xmax - self.xmin)
        sy = (MH - 140) / top
        self.s = min(sx, sy)
        self.ox = 110 + ((MW - 150) - (self.xmax - self.xmin) * self.s) / 2 - self.xmin * self.s
        self.gy = MH - 60
        self.bg = self._background()

    def w2s(self, x, y):
        return self.ox + x * self.s, self.gy - y * self.s

    def _background(self):
        col = Image.new("RGB", (1, 64))
        for i in range(64):
            col.putpixel((0, i), lerpc((74, 140, 214), (196, 226, 248), i / 63))
        img = col.resize((MW, MH))
        d = ImageDraw.Draw(img, "RGBA")
        rnd = random.Random(3)
        for _ in range(9):
            x, y, w = rnd.uniform(0, MW), rnd.uniform(30, MH * 0.6), rnd.uniform(80, 220)
            d.ellipse([x, y, x + w, y + w * 0.25], fill=(255, 255, 255, 120))
        d.rectangle([0, self.gy, MW, MH], fill=(92, 150, 72))
        d.rectangle([0, self.gy, MW, self.gy + 4], fill=(70, 120, 55))
        # altitude ruler
        top_m = (self.gy - 40) / self.s
        step = nice_step(top_m / 6)
        h = 0.0
        while h <= top_m:
            _, yy = self.w2s(0, h)
            d.line([(70, yy), (MW - 20, yy)], fill=(255, 255, 255, 50))
            d.text((64, yy), f"{h:,.0f} m", fill=(255, 255, 255), font=font(12, True), anchor="rm")
            d.text((64, yy + 13), f"{h * 3.281:,.0f} ft", fill=(230, 240, 255), font=font(10), anchor="rm")
            h += step
        # launch pad + rail
        px, py = self.w2s(0, 0)
        d.rectangle([px - 14, py - 6, px + 14, py], fill=(70, 70, 70))
        return img

    def at(self, t):
        i = max(0, min(bisect.bisect_right(self.r.t, t) - 1, len(self.r.t) - 1))
        return i

    def frame(self, t, units="ft"):
        r = self.r
        img = self.bg.copy()
        d = ImageDraw.Draw(img, "RGBA")
        i = self.at(t)
        # apogee marker
        _, ay = self.w2s(0, r.apogee)
        d.line([(70, ay), (MW - 20, ay)], fill=(255, 210, 80, 160), width=2)
        d.text((MW - 24, ay - 4), f"APOGEE {r.apogee * 3.281:,.0f} ft · {r.apogee:,.0f} m", fill=(255, 230, 150), font=font(12, True), anchor="rb")
        # full path faint, flown path solid
        pts = [self.w2s(x, y) for x, y in zip(r.x[::3], r.y[::3])]
        if len(pts) > 1:
            d.line(pts, fill=(255, 255, 255, 70), width=1)
        flown = [self.w2s(x, y) for x, y in zip(r.x[: i + 1: 2], r.y[: i + 1: 2])]
        if len(flown) > 1:
            d.line(flown, fill=(255, 255, 255, 200), width=2)
        # smoke trail from the motor
        smoke = Image.new("RGBA", (MW // 2, MH // 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(smoke)
        j0 = self.at(max(0, t - 6))
        for j in range(j0, i + 1, 2):
            if r.t[j] > self.motor.burn + 0.6:
                break
            age = t - r.t[j]
            sxp, syp = self.w2s(r.x[j], r.y[j])
            rad = 3 + age * 7
            a = int(max(0, 170 - age * 28))
            sd.ellipse([(sxp - rad) / 2, (syp - rad) / 2, (sxp + rad) / 2, (syp + rad) / 2], fill=(240, 240, 240, a))
        smoke = smoke.filter(ImageFilter.GaussianBlur(2)).resize((MW, MH))
        img.paste(smoke, (0, 0), smoke)
        # rocket
        x, y = r.x[i], r.y[i]
        sxp, syp = self.w2s(x, y)
        ph = r.phase[i]
        if i + 1 < len(r.t):
            vx, vy = r.x[i + 1] - x, r.y[i + 1] - y
        else:
            vx, vy = 0, -1
        if ph in ("main", "drogue", "landed"):
            ang = 12.0 if ph != "landed" else 90.0
        else:
            ang = math.degrees(math.atan2(vx, vy)) if (vx or vy) else 0.0
        self._rocket(img, sxp, syp, ang, r.thrust[i] > 0, t, ph)
        # HUD
        alt = r.y[i]
        v = r.v[i]
        d.rounded_rectangle([86, 14, 470, 104], 10, fill=(10, 18, 34, 185))
        if units == "ft":
            big = [(f"{alt * 3.281:,.0f}", "ft altitude"), (f"{v * 2.237:,.0f}", "mph"), (f"{r.a[i]:.1f}", "g")]
        else:
            big = [(f"{alt:,.0f}", "m altitude"), (f"{v:,.0f}", "m/s"), (f"{r.a[i]:.1f}", "g")]
        for k, (val, lab) in enumerate(big):
            cx = 100 + k * 125
            d.text((cx, 26), val, fill=WHITE, font=font(30, True), anchor="la")
            d.text((cx, 70), lab, fill=(170, 185, 215), font=font(12, True), anchor="la")
        label = {"boost": "MOTOR BURNING", "coast": "COASTING", "drogue": "UNDER DROGUE", "main": "UNDER PARACHUTE", "landed": "LANDED"}[ph]
        d.text((100, 88), f"T+{r.t[i]:5.1f} s  ·  {label}", fill=(255, 190, 90), font=font(11, True), anchor="la")
        d.text((MW - 20, 20), f"{self.kit.name}  ·  {self.motor.maker} {self.motor.code}", fill=WHITE, font=font(13, True), anchor="ra")
        return img

    def _rocket(self, img, sx, sy, ang, burning, t, phase):
        L = 54 if self.kit.mount_mm >= 38 else 44
        Wd = max(7, int(L * self.kit.dia_mm / (self.kit.length_cm * 10) * 1.9))
        spr = Image.new("RGBA", (L * 3, L * 3), (0, 0, 0, 0))
        d = ImageDraw.Draw(spr)
        cx, cy = L * 1.5, L * 1.5
        col = hexc(self.kit.color)
        top = cy - L / 2
        d.rectangle([cx - Wd / 2, top + Wd, cx + Wd / 2, cy + L / 2], fill=col)
        d.rectangle([cx - Wd / 2, top + Wd, cx - Wd / 6, cy + L / 2], fill=shade(col, 1.2))
        d.polygon([(cx - Wd / 2, top + Wd), (cx + Wd / 2, top + Wd), (cx, top - Wd * 0.6)], fill=(240, 240, 240))
        fin = Wd * 1.1
        d.polygon([(cx - Wd / 2, cy + L / 2 - fin * 1.4), (cx - Wd / 2 - fin, cy + L / 2 + 2), (cx - Wd / 2, cy + L / 2)], fill=shade(col, 0.7))
        d.polygon([(cx + Wd / 2, cy + L / 2 - fin * 1.4), (cx + Wd / 2 + fin, cy + L / 2 + 2), (cx + Wd / 2, cy + L / 2)], fill=shade(col, 0.7))
        if burning:
            rnd = random.Random(int(t * 60))
            fl = L * (0.55 + 0.25 * rnd.random()) * (1.3 if self.motor.kind == "composite" else 1.0)
            c_out = (255, 140, 40) if self.motor.kind == "black powder" else (255, 120, 200) if self.motor.code.endswith("R") else (255, 230, 150)
            d.polygon([(cx - Wd * 0.35, cy + L / 2), (cx + Wd * 0.35, cy + L / 2), (cx, cy + L / 2 + fl)], fill=c_out)
            d.polygon([(cx - Wd * 0.18, cy + L / 2), (cx + Wd * 0.18, cy + L / 2), (cx, cy + L / 2 + fl * 0.55)], fill=(255, 255, 230))
        spr = spr.rotate(-ang, resample=Image.BICUBIC, center=(cx, cy))
        img.paste(spr, (int(sx - cx), int(sy - cy)), spr)
        if phase in ("main", "drogue"):
            d2 = ImageDraw.Draw(img, "RGBA")
            rr = 34 if phase == "main" else 16
            top_y = sy - L * 0.5 - 18 - rr * 1.6
            d2.pieslice([sx - rr, top_y, sx + rr, top_y + rr * 1.4], 180, 360, fill=(255, 80, 60) if phase == "main" else (255, 200, 40))
            for k in (-1, -0.3, 0.3, 1):
                d2.line([(sx + k * rr, top_y + rr * 0.7), (sx, sy - L * 0.5)], fill=(255, 255, 255, 200), width=1)


def nice_step(x):
    p = 10 ** math.floor(math.log10(max(x, 1e-6)))
    for m in (1, 2, 5, 10):
        if m * p >= x:
            return m * p
    return 10 * p
