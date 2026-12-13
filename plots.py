"""Matplotlib drawing for the simulator (no tkinter here, so it can be tested headless)."""
import math
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from matplotlib.collections import LineCollection

import physics as P

BG = "#0b1020"
AX = "#10172e"
GRID = "#24305a"
INK = "#e8ecff"
MUTED = "#9aa6d1"
STAGE_COLORS = ["#ff7a3d", "#ffd166", "#ff5fa2"]
COAST = "#7fd6ff"
GHOST = "#5b6799"


class TrajectoryFigure:
    def __init__(self):
        self.fig = Figure(figsize=(10, 6.4), dpi=100, facecolor=BG)
        gs = self.fig.add_gridspec(2, 2, width_ratios=[1.55, 1], left=0.02, right=0.97, top=0.97, bottom=0.08,
                                   wspace=0.18, hspace=0.32)
        self.ax = self.fig.add_subplot(gs[:, 0])
        self.ax_alt = self.fig.add_subplot(gs[0, 1])
        self.ax_spd = self.fig.add_subplot(gs[1, 1])
        self.markers = []
        self.inset = None

    def _style(self, ax, title, xlabel, ylabel):
        ax.set_facecolor(AX)
        ax.set_title(title, color=INK, fontsize=10.5, loc="left", pad=6)
        ax.set_xlabel(xlabel, color=MUTED, fontsize=9)
        ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
        ax.tick_params(colors=MUTED, labelsize=8.5)
        for s in ax.spines.values():
            s.set_color(GRID)
        ax.grid(True, color=GRID, linewidth=0.6)

    def _segments(self, r):
        """Split the path into pieces by stage so each gets its own colour."""
        pieces = []
        start = 0
        for i in range(1, len(r.t)):
            if r.stage[i] != r.stage[start] or i == len(r.t) - 1:
                pieces.append((r.stage[start], start, i))
                start = i
        return pieces

    def draw(self, r, prev=None):
        ax = self.ax
        ax.clear()
        for child in list(ax.child_axes):
            child.remove()
        self.inset = None
        ax.set_facecolor(BG)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)

        RE = P.R_EARTH / 1000
        # atmosphere glow + Earth
        for k, a in [(100, 0.05), (50, 0.08)]:
            ax.add_patch(Circle((0, 0), RE + k, color="#4aa3ff", alpha=a, lw=0))
        ax.add_patch(Circle((0, 0), RE, color="#1d4f91", lw=0))
        ax.add_patch(Circle((0, 0), RE, fill=False, color="#6fb6ff", lw=1.2))
        # a few faint continents-ish latitude lines for depth
        for lat in (-60, -30, 0, 30, 60):
            rr = RE * math.cos(math.radians(lat))
            ax.plot([-rr, rr], [RE * math.sin(math.radians(lat))] * 2, color="#2b65ad", lw=0.6, alpha=0.6)

        xs = [v / 1000 for v in r.x]
        ys = [v / 1000 for v in r.y]
        if prev is not None:
            ax.plot([v / 1000 for v in prev.x], [v / 1000 for v in prev.y], color=GHOST, lw=1.2, ls="--",
                    label="Last flight")
        for stage, a, b in self._segments(r):
            col = COAST if stage < 0 else STAGE_COLORS[stage % 3]
            ax.plot(xs[a:b + 1], ys[a:b + 1], color=col, lw=2.2, solid_capstyle="round", zorder=5)
        ax.plot([0], [RE], marker="^", color="#ffffff", ms=6)

        # framing: whole planet for big flights, a close-up for short hops
        sweep = abs(math.atan2(r.x[-1], r.y[-1])) if r.outcome == "crash" else 99
        top = max(r.alt) / 1000
        if r.outcome in ("crash", "suborbital") and sweep < 0.6 and top < 2500:
            minx, maxx = min(xs), max(xs)
            miny, maxy = min(ys), max(ys)
            span = max(maxx - minx, (maxy - miny) * 1.6, 200) * 1.25
            cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
            ax.set_xlim(cx - span / 2, cx + span / 2)
            ax.set_ylim(cy - span / 3.2, cy + span / 3.2)
            title = "Flight path (close-up)"
        else:
            ext = max(RE * 1.12, max(math.hypot(a, b) for a, b in zip(xs, ys)) * 1.08)
            ax.set_xlim(-ext, ext)
            ax.set_ylim(-ext, ext)
            title = "Flight path around Earth"
            self._inset(r, prev)
        ax.set_title(title, color=INK, fontsize=10.5, loc="left", pad=6)

        # legend chips
        handles = []
        used = sorted({s for s in r.stage if s >= 0})
        for s in used:
            handles.append(ax.plot([], [], color=STAGE_COLORS[s % 3], lw=3, label=f"Stage {s+1} firing")[0])
        handles.append(ax.plot([], [], color=COAST, lw=3, label="Coasting")[0])
        if prev is not None:
            handles.append(ax.plot([], [], color=GHOST, lw=1.5, ls="--", label="Last flight")[0])
        leg = ax.legend(handles=handles, loc="lower left", fontsize=8.5, frameon=False, labelcolor=INK)

        # charts
        for a2, key, title, yl, scale in [
            (self.ax_alt, "alt", "Altitude", "km", 1000),
            (self.ax_spd, "speed", "Speed", "m/s", 1),
        ]:
            a2.clear()
            self._style(a2, title, "time (min)", yl)
            if prev is not None:
                a2.plot([t / 60 for t in prev.t], [v / scale for v in getattr(prev, key)], color=GHOST, lw=1.1, ls="--")
            for stage, a, b in self._segments(r):
                col = COAST if stage < 0 else STAGE_COLORS[stage % 3]
                a2.plot([t / 60 for t in r.t[a:b + 1]], [v / scale for v in getattr(r, key)[a:b + 1]], color=col, lw=1.8)
            # show the launch and a bit of coast, not three empty hours
            tmax = r.t[-1] / 60
            if r.outcome == "orbit" and r.burnout_t:
                tmax = min(tmax, max(r.burnout_t / 60 * 3, 30))
            a2.set_xlim(0, tmax)
        self.markers = []

    def _inset(self, r, prev):
        """Close-up of the climb: altitude against distance travelled over the ground."""
        ins = self.ax.inset_axes([0.6, 0.66, 0.38, 0.3])
        self.inset = ins
        self._style(ins, "Climb close-up", "downrange km", "alt km")
        ins.title.set_fontsize(9)
        tcut = (r.burnout_t or r.t[-1]) * 1.25
        if prev is not None:
            n = [i for i, t in enumerate(prev.t) if t <= tcut]
            ins.plot([prev.downrange[i] / 1000 for i in n], [prev.alt[i] / 1000 for i in n], color=GHOST, lw=1, ls="--")
        for stage, a, b in self._segments(r):
            idx = [i for i in range(a, b + 1) if r.t[i] <= tcut]
            if not idx:
                continue
            col = COAST if stage < 0 else STAGE_COLORS[stage % 3]
            ins.plot([r.downrange[i] / 1000 for i in idx], [r.alt[i] / 1000 for i in idx], color=col, lw=1.6)
        ins.set_xlim(left=0)
        ins.set_ylim(bottom=0)

    def mark(self, r, i):
        for m in self.markers:
            m.remove()
        self.markers = []
        x, y = r.x[i] / 1000, r.y[i] / 1000
        self.markers.append(self.ax.plot([x], [y], "o", color="#ffffff", ms=7, mec="#ff7a3d", mew=2, zorder=10)[0])
        if self.inset is not None:
            xl = self.inset.get_xlim()
            d = r.downrange[i] / 1000
            if xl[0] <= d <= xl[1]:
                self.markers.append(self.inset.plot([d], [r.alt[i] / 1000], "o", color="#ffffff", ms=4, zorder=10)[0])
        tm = r.t[i] / 60
        for a2, v in [(self.ax_alt, r.alt[i] / 1000), (self.ax_spd, r.speed[i])]:
            self.markers.append(a2.axvline(tm, color="#ffffff", lw=0.8, alpha=0.5))
            self.markers.append(a2.plot([tm], [v], "o", color="#ffffff", ms=5)[0])
