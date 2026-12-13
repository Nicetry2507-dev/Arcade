"""Rocket Trajectory Simulator 2 — desktop app.

Tabs: Launch (livestream-style mission view), Flight data (graphs),
Model & high power (hobby rockets), Engines (reference tables)."""
import sys
import time
import tkinter as tk
from tkinter import ttk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from PIL import Image, ImageTk

import physics as P
import model as M
from rockets import ROCKETS, E
from missions import MISSIONS
from render import MissionRenderer, W as RW, H as RH
from model_render import ModelRenderer, MW, MH

BG = "#0b0f19"
PANEL = "#121826"
FIELD = "#0d1220"
INK = "#e9edf7"
MUTED = "#8f9ab5"
ACCENT = "#ff7a2e"


def style(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", background=PANEL, foreground=INK, fieldbackground=FIELD, font=("Segoe UI", 10), bordercolor="#25304a")
    st.configure("TFrame", background=PANEL)
    st.configure("Dark.TFrame", background=BG)
    st.configure("TLabel", background=PANEL, foreground=INK)
    st.configure("Dark.TLabel", background=BG, foreground=INK)
    st.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
    st.configure("H.TLabel", background=PANEL, foreground=ACCENT, font=("Segoe UI Semibold", 11))
    st.configure("Big.TLabel", background=PANEL, foreground=INK, font=("Segoe UI Semibold", 22))
    st.configure("Warn.TLabel", background=PANEL, foreground="#ffb35c")
    st.configure("TNotebook", background=BG, borderwidth=0)
    st.configure("TNotebook.Tab", background="#1a2236", foreground=MUTED, padding=(16, 7), font=("Segoe UI Semibold", 10))
    st.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", INK)])
    st.configure("TButton", background="#222c45", foreground=INK, padding=(10, 5), borderwidth=0)
    st.map("TButton", background=[("active", "#2d3a5c"), ("pressed", "#34436b")])
    st.configure("Go.TButton", background=ACCENT, foreground="#1d0b00", font=("Segoe UI Semibold", 11), padding=(14, 6))
    st.map("Go.TButton", background=[("active", "#ff9a5e")])
    st.configure("Speed.TButton", padding=(7, 4))
    st.configure("On.TButton", background="#e9edf7", foreground="#0b0f19", padding=(7, 4))
    st.map("On.TButton", background=[("active", "#ffffff")])
    st.configure("TCombobox", fieldbackground=FIELD, foreground=INK, arrowcolor=INK, background="#222c45")
    st.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", INK)],
           selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", INK)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", "#2d3a5c")
    st.configure("TEntry", fieldbackground=FIELD, foreground=INK, insertcolor=INK)
    st.configure("TCheckbutton", background=PANEL, foreground=INK, indicatorbackground=FIELD, indicatorforeground=ACCENT)
    st.map("TCheckbutton", background=[("active", PANEL)])
    st.configure("TRadiobutton", background=PANEL, foreground=INK, indicatorbackground=FIELD, indicatorforeground=ACCENT)
    st.map("TRadiobutton", background=[("active", PANEL)])
    st.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=INK, rowheight=24, borderwidth=0)
    st.configure("Treeview.Heading", background="#1a2236", foreground=INK, font=("Segoe UI Semibold", 10))
    st.map("Treeview", background=[("selected", "#2d3a5c")])
    st.configure("Horizontal.TScale", background=PANEL, troughcolor="#222c45")


class ImageView(tk.Label):
    """Shows a PIL image scaled to fit, keeping the aspect ratio."""
    def __init__(self, parent, aspect):
        super().__init__(parent, bg="#000000", bd=0, highlightthickness=0)
        self.aspect = aspect
        self.photo = None

    def show(self, img):
        w, h = max(50, self.winfo_width()), max(50, self.winfo_height())
        if w / h > self.aspect:
            w = int(h * self.aspect)
        else:
            h = int(w / self.aspect)
        if (w, h) != img.size:
            img = img.resize((w, h), Image.BILINEAR)
        self.photo = ImageTk.PhotoImage(img)
        self.configure(image=self.photo)


class Player:
    """Shared playback controls: play/pause, speed buttons, time slider."""
    def __init__(self, parent, speeds, on_change):
        self.frame = ttk.Frame(parent)
        self.on_change = on_change
        self.t0, self.t1 = 0.0, 1.0
        self.t = 0.0
        self.speed = speeds[0]
        self.playing = False
        self.play_btn = ttk.Button(self.frame, text="❚❚  Pause", width=10, command=self.toggle)
        self.play_btn.pack(side="left")
        ttk.Button(self.frame, text="⟲ Restart", command=self.restart).pack(side="left", padx=(6, 10))
        self.sbtn = {}
        for s in speeds:
            b = ttk.Button(self.frame, text=f"{s:g}×", style="Speed.TButton", width=5, command=lambda s=s: self.set_speed(s))
            b.pack(side="left", padx=1)
            self.sbtn[s] = b
        self.var = tk.DoubleVar(value=0)
        self.scale = ttk.Scale(self.frame, from_=0, to=1, variable=self.var, command=self._scrub)
        self.scale.pack(side="left", fill="x", expand=True, padx=12)
        self.set_speed(speeds[0])
        self._last = time.perf_counter()
        self._scrubbing = False

    def set_range(self, t0, t1):
        self.t0, self.t1 = t0, t1
        self.t = t0

    def set_speed(self, s):
        self.speed = s
        for k, b in self.sbtn.items():
            b.configure(style="On.TButton" if k == s else "Speed.TButton")

    def toggle(self):
        self.playing = not self.playing
        if self.playing and self.t >= self.t1:
            self.t = self.t0
        self.play_btn.configure(text="❚❚  Pause" if self.playing else "▶  Play")
        self._last = time.perf_counter()

    def restart(self):
        self.t = self.t0
        self.playing = False
        self.toggle()

    def _scrub(self, _v):
        if self._scrubbing:
            return
        self.t = self.t0 + self.var.get() * (self.t1 - self.t0)
        self.on_change()

    def tick(self):
        now = time.perf_counter()
        dt = min(0.25, now - self._last)
        self._last = now
        if self.playing:
            self.t += dt * self.speed
            if self.t >= self.t1:
                self.t = self.t1
                self.playing = False
                self.play_btn.configure(text="▶  Play")
        self._scrubbing = True
        self.var.set((self.t - self.t0) / max(1e-9, self.t1 - self.t0))
        self._scrubbing = False


def fmt_t(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


# ===================================================================== Launch tab
class LaunchTab:
    def __init__(self, nb, app):
        self.app = app
        f = ttk.Frame(nb, padding=(10, 8))
        nb.add(f, text="  Launch  ")
        self.f = f
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="Rocket", style="Muted.TLabel").pack(side="left")
        self.rocket = tk.StringVar(value=ROCKETS[0].name)
        cb = ttk.Combobox(top, textvariable=self.rocket, values=[r.name for r in ROCKETS], state="readonly", width=22)
        cb.pack(side="left", padx=(6, 14))
        cb.bind("<<ComboboxSelected>>", lambda e: self.pick())
        ttk.Label(top, text="Payload t", style="Muted.TLabel").pack(side="left")
        self.payload = tk.StringVar()
        ttk.Entry(top, textvariable=self.payload, width=7).pack(side="left", padx=(6, 14))
        ttk.Label(top, text="Target orbit km", style="Muted.TLabel").pack(side="left")
        self.target = tk.StringVar()
        ttk.Entry(top, textvariable=self.target, width=7).pack(side="left", padx=(6, 14))
        ttk.Button(top, text="🚀  Launch", style="Go.TButton", command=self.launch).pack(side="left")
        self.err = ttk.Label(top, text="", style="Warn.TLabel")
        self.err.pack(side="left", padx=12)

        self.view = ImageView(f, RW / RH)
        self.view.pack(fill="both", expand=True, pady=(8, 6))
        self.player = Player(f, [1, 2, 5, 10, 30, 100], self.draw)
        self.player.frame.pack(fill="x")
        self.info = ttk.Label(f, text="", style="Muted.TLabel", wraplength=1200, justify="left")
        self.info.pack(fill="x", pady=(6, 0))
        self.renderer = None
        self.pick()

    def rocket_def(self):
        return next(r for r in ROCKETS if r.name == self.rocket.get())

    def pick(self):
        r = self.rocket_def()
        self.payload.set(f"{r.payload_t:g}")
        self.target.set(f"{r.target_km:g}")
        self.launch()

    def launch(self):
        r = self.rocket_def()
        try:
            pl = float(self.payload.get())
            tg = float(self.target.get())
            if not (0 <= pl <= 500 and 0 <= tg <= 5000):
                raise ValueError
        except ValueError:
            self.err.configure(text="Payload must be 0–500 t and target orbit 0–5000 km.")
            return
        self.err.configure(text="")
        self.app.root.configure(cursor="watch")
        self.app.root.update_idletasks()
        res = P.simulate(r, payload_t=pl, target_km=tg)
        self.app.root.configure(cursor="")
        self.res = res
        self.renderer = MissionRenderer(res)
        end = (res.orbit_t or res.samples[-1].t) + 60
        end = min(end, res.samples[-1].t)
        self.player.set_range(-10.0, end)
        self.player.playing = False
        self.player.toggle()
        h = sum(s.length_m for s in r.stages) + r.fairing_m
        eng = "  +  ".join(f"{s.name}: " + ", ".join(f"{c}× {E[k].name}" for k, c in s.engines) for s in r.stages)
        if r.boosters:
            eng += f"  +  {r.boosters.count}× {r.boosters.name} ({r.boosters.engines_each}× {E[r.boosters.engine].name} each)"
        outcome = {"orbit": f"Reached orbit: {res.periapsis/1000:,.0f} × {res.apoapsis/1000:,.0f} km",
                   "low orbit": "Very low orbit: it will decay quickly",
                   "suborbital": "Did not reach orbit (suborbital)", "crash": "Fell back to Earth", "escape": "Escaped Earth"}[res.outcome]
        self.info.configure(text=f"{r.name} · {r.maker} · {r.country} · first flight {r.first_flight} · {h:.0f} m tall · "
                                 f"{res.liftoff_mass_t:,.0f} t at liftoff · {res.liftoff_thrust_kn:,.0f} kN liftoff thrust\n"
                                 f"{eng}\n{r.blurb}   ▸ {outcome}.  Max-Q {res.max_q/1000:.1f} kPa.")
        if self.app.data_tab is not None:
            self.app.data_tab.load(res)

    def draw(self):
        if self.renderer:
            self.view.show(self.renderer.frame(self.player.t, anim=time.perf_counter()))

    def tick(self):
        self.player.tick()
        self.draw()



# ===================================================================== Real missions tab
OUTCOME_MARK = {"success": "✓", "partial": "◐", "failure": "✗"}
OUTCOME_TEXT = {"success": "Success", "partial": "Partly successful", "failure": "Failure"}


class MissionsTab:
    def __init__(self, nb, app):
        self.app = app
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="  Real missions  ")
        left = ttk.Frame(f, width=380)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="Real missions", style="H.TLabel").pack(anchor="w")
        ttk.Label(left, text="Real flights, re-flown with this app's physics.  ✓ success  ◐ partial  ✗ failure",
                  style="Muted.TLabel", wraplength=370).pack(anchor="w", pady=(0, 6))
        tf = ttk.Frame(left)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=("date",), show="tree headings", height=14, selectmode="browse")
        self.tree.heading("#0", text="Mission")
        self.tree.heading("date", text="Date")
        self.tree.column("#0", width=230, stretch=True)
        self.tree.column("date", width=120, anchor="w")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.by_iid = {}
        for r in ROCKETS:
            ms = [m for m in MISSIONS if m.rocket == r.name]
            if not ms:
                continue
            parent = self.tree.insert("", "end", text=r.name, open=True)
            for m in ms:
                iid = self.tree.insert(parent, "end", text=f"{OUTCOME_MARK[m.outcome]}  {m.name}", values=(m.date,))
                self.by_iid[iid] = m
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.title = ttk.Label(left, text="", font=("Segoe UI Semibold", 15), wraplength=370)
        self.title.pack(anchor="w", pady=(8, 0))
        self.meta = ttk.Label(left, text="", style="Muted.TLabel", wraplength=370, justify="left")
        self.meta.pack(anchor="w")
        self.summary = ttk.Label(left, text="", wraplength=370, justify="left")
        self.summary.pack(anchor="w", pady=(4, 0))
        ttk.Label(left, text="Crew-loss accidents (Challenger, Columbia) are not replayed here.", style="Muted.TLabel",
                  wraplength=370).pack(anchor="w", side="bottom", pady=(6, 0))

        right = ttk.Frame(f)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.view = ImageView(right, RW / RH)
        self.view.pack(fill="both", expand=True)
        self.player = Player(right, [1, 2, 5, 10, 30, 100], self.draw)
        self.player.frame.pack(fill="x", pady=(6, 0))
        self.renderer = None
        self.res = None
        first = next(iter(self.by_iid))
        self.tree.selection_set(first)
        self.tree.see(first)

    def select(self, name):
        for iid, m in self.by_iid.items():
            if m.name == name:
                self.tree.selection_set(iid)
                self.tree.see(iid)
                self.load(m)
                return

    def on_select(self, _e=None):
        sel = self.tree.selection()
        if sel and sel[0] in self.by_iid:
            m = self.by_iid[sel[0]]
            if self.res is not None and getattr(self.res, "mission", None) is m:
                return   # already loaded (avoids reloading when selected from code)
            self.load(m)

    def load(self, m):
        r = next(x for x in ROCKETS if x.name == m.rocket)
        self.app.root.configure(cursor="watch")
        self.app.root.update_idletasks()
        res = P.simulate(r, payload_t=m.payload_t, target_km=m.target_km, mission=m)
        self.app.root.configure(cursor="")
        self.res = res
        self.renderer = MissionRenderer(res)
        if res.lost_t is not None:
            end = res.lost_t + 12
        else:
            end = (res.orbit_t or res.samples[-1].t) + 90
        end = min(end, res.samples[-1].t + (12 if res.lost_t is not None else 0))
        self.player.set_range(-10.0, end)
        self.player.playing = False
        self.player.toggle()
        self.title.configure(text=f"{OUTCOME_MARK[m.outcome]}  {m.name}")
        meta = [f"{m.rocket} · {m.date}", f"Payload: {m.payload}", f"Result: {OUTCOME_TEXT[m.outcome]}"]
        if m.crew:
            meta.insert(1, f"Crew: {m.crew}")
        if m.config_note:
            meta.append(m.config_note)
        self.meta.configure(text="\n".join(meta))
        self.summary.configure(text=m.summary)
        if self.app.data_tab is not None:
            self.app.data_tab.load(res)

    def draw(self):
        if self.renderer:
            self.view.show(self.renderer.frame(self.player.t, anim=time.perf_counter()))

    def tick(self):
        self.player.tick()
        self.draw()


# ===================================================================== Flight data tab
class DataTab:
    def __init__(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="  Flight data  ")
        left = ttk.Frame(f, width=330)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.title = ttk.Label(left, text="", style="Big.TLabel", wraplength=320)
        self.title.pack(anchor="w")
        self.stats = ttk.Label(left, text="", justify="left", font=("Segoe UI", 11))
        self.stats.pack(anchor="w", pady=(8, 10))
        ttk.Label(left, text="Mission events", style="H.TLabel").pack(anchor="w")
        self.log = tk.Text(left, bg=FIELD, fg=INK, relief="flat", font=("Consolas", 10), height=20, highlightthickness=0)
        self.log.pack(fill="both", expand=True)
        self.fig = Figure(figsize=(8, 6), dpi=100, facecolor=PANEL)
        self.canvas = FigureCanvasTkAgg(self.fig, master=f)
        self.canvas.get_tk_widget().pack(side="left", fill="both", expand=True, padx=(10, 0))

    def load(self, res):
        r = res.rocket
        m = getattr(res, "mission", None)
        self.title.configure(text=f"{m.name} ({r.name})" if m else r.name)
        stats = [("Outcome", {"orbit": "orbit ✓", "lost": "vehicle lost ✗", "suborbital-planned": "planned suborbital test ✓"}.get(res.outcome, res.outcome)),
                 ("Orbit", f"{res.periapsis/1000:,.0f} × {res.apoapsis/1000:,.0f} km" if res.outcome in ("orbit", "low orbit") else "—"),
                 ("Liftoff mass", f"{res.liftoff_mass_t:,.0f} t"),
                 ("Liftoff thrust", f"{res.liftoff_thrust_kn:,.0f} kN"),
                 ("Max-Q", f"{res.max_q/1000:.1f} kPa at T+{fmt_t(res.max_q_t)}"),
                 ("Peak g-force", f"{res.max_g:.1f} g"),
                 ("Ideal Δv (core stack)", f"{res.delta_v:,.0f} m/s"),
                 ("Time to orbit", f"T+{fmt_t(res.orbit_t)}" if res.orbit_t else "—")]
        self.stats.configure(text="\n".join(f"{a}:  {b}" for a, b in stats))
        self.log.delete("1.0", "end")
        for e in res.events:
            self.log.insert("end", f"T+{fmt_t(e.t):>7}  {e.label}\n")
        S = res.samples
        tend = (res.lost_t or res.orbit_t or S[-1].t) * 1.15
        S = [s for s in S if s.t <= tend]
        t = [s.t / 60 for s in S]
        self.fig.clear()
        axes = self.fig.subplots(2, 2)
        series = [(axes[0][0], [s.alt / 1000 for s in S], "Altitude", "km"),
                  (axes[0][1], [s.speed * 3.6 for s in S], "Speed (inertial)", "km/h"),
                  (axes[1][0], [s.g for s in S], "Engine acceleration", "g"),
                  (axes[1][1], [s.q / 1000 for s in S], "Dynamic pressure (Max-Q)", "kPa")]
        for ax, y, title, unit in series:
            ax.set_facecolor(FIELD)
            ax.plot(t, y, color=ACCENT, lw=1.8)
            ax.set_title(title, color=INK, fontsize=10, loc="left")
            ax.set_xlabel("minutes after liftoff", color=MUTED, fontsize=8.5)
            ax.set_ylabel(unit, color=MUTED, fontsize=8.5)
            ax.tick_params(colors=MUTED, labelsize=8)
            ax.grid(True, color="#25304a", lw=0.6)
            for sp in ax.spines.values():
                sp.set_color("#25304a")
            for e in res.events:
                if e.key in ("maxq", "bsep") or e.key.startswith(("cut", "sep")):
                    if e.t <= tend:
                        ax.axvline(e.t / 60, color="#3b4766", lw=0.8, ls="--")
        self.fig.tight_layout()
        self.canvas.draw_idle()


# ===================================================================== Model rocket tab
class ModelTab:
    def __init__(self, nb, app):
        self.app = app
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="  Model & high power  ")
        left = ttk.Frame(f, width=360)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="Model & high-power rockets", style="H.TLabel").pack(anchor="w")
        ttk.Label(left, text="Pick a rocket and a real motor, then fly it.", style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        g = ttk.Frame(left)
        g.pack(fill="x")
        self.kit = tk.StringVar(value=M.KITS[1].name)
        self.motor = tk.StringVar()
        self.delay = tk.StringVar()
        self.all_motors = tk.BooleanVar(value=False)
        self.v = {k: tk.StringVar() for k in ["mass", "dia", "cd", "chute", "angle", "rail", "wind"]}
        row = 0

        def lab(text):
            nonlocal row
            ttk.Label(g, text=text, style="Muted.TLabel").grid(row=row, column=0, sticky="w", pady=3)

        lab("Rocket")
        kc = ttk.Combobox(g, textvariable=self.kit, values=[k.name for k in M.KITS], state="readonly", width=30)
        kc.grid(row=row, column=1, sticky="w")
        kc.bind("<<ComboboxSelected>>", lambda e: self.load_kit())
        row += 1
        lab("Motor")
        self.mc = ttk.Combobox(g, textvariable=self.motor, state="readonly", width=30)
        self.mc.grid(row=row, column=1, sticky="w")
        self.mc.bind("<<ComboboxSelected>>", lambda e: self.pick_motor())
        row += 1
        ttk.Checkbutton(g, text="Show motors of every size", variable=self.all_motors, command=self.fill_motors).grid(row=row, column=1, sticky="w")
        row += 1
        lab("Ejection delay")
        self.dc = ttk.Combobox(g, textvariable=self.delay, state="readonly", width=30)
        self.dc.grid(row=row, column=1, sticky="w")
        row += 1
        for key, text in [("mass", "Rocket mass (g, no motor)"), ("dia", "Body diameter (mm)"), ("cd", "Drag coefficient"),
                          ("chute", "Parachute diameter (cm)"), ("angle", "Launch angle (°)"), ("rail", "Rail / rod length (m)"),
                          ("wind", "Wind (m/s)")]:
            lab(text)
            e = ttk.Entry(g, textvariable=self.v[key], width=10)
            e.grid(row=row, column=1, sticky="w")
            e.bind("<Return>", lambda _e: self.fly())
            row += 1
        self.units = tk.StringVar(value="ft")
        u = ttk.Frame(left)
        u.pack(anchor="w", pady=(6, 6))
        ttk.Radiobutton(u, text="Feet / mph", variable=self.units, value="ft", command=self.draw).pack(side="left")
        ttk.Radiobutton(u, text="Meters / m/s", variable=self.units, value="m", command=self.draw).pack(side="left", padx=10)
        ttk.Button(left, text="🚀  Fly", style="Go.TButton", command=self.fly).pack(anchor="w", pady=(2, 8))
        self.big = ttk.Label(left, text="", style="Big.TLabel")
        self.big.pack(anchor="w")
        self.stats = ttk.Label(left, text="", justify="left")
        self.stats.pack(anchor="w", pady=(2, 6))
        self.warn = ttk.Label(left, text="", style="Warn.TLabel", wraplength=340, justify="left")
        self.warn.pack(anchor="w")

        right = ttk.Frame(f)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.view = ImageView(right, MW / MH)
        self.view.pack(fill="both", expand=True)
        self.player = Player(right, [1, 3, 10, 30], self.draw)
        self.player.frame.pack(fill="x", pady=(6, 0))
        self.renderer = None
        self.load_kit()

    def kit_def(self):
        return next(k for k in M.KITS if k.name == self.kit.get())

    def load_kit(self):
        k = self.kit_def()
        for key, val in [("mass", k.mass_g), ("dia", k.dia_mm), ("cd", k.cd), ("chute", k.chute_cm), ("angle", 5), ("rail", k.rail_m), ("wind", 3)]:
            self.v[key].set(f"{val:g}")
        self.fill_motors(select=k.motor)

    def motor_label(self, m):
        return f"{m.code}  ·  {m.maker} · {m.cls} class · {m.impulse:g} N·s · {m.dia_mm} mm"

    def fill_motors(self, select=None):
        k = self.kit_def()
        ms = M.MOTORS if self.all_motors.get() else [m for m in M.MOTORS if m.dia_mm == k.mount_mm]
        self.mlist = ms
        self.mc.configure(values=[self.motor_label(m) for m in ms])
        cur = select or (self.motor.get().split()[0] if self.motor.get() else k.motor)
        m = next((m for m in ms if m.code == cur), ms[0])
        self.motor.set(self.motor_label(m))
        self.pick_motor()

    def motor_def(self):
        return M.MOTOR_BY_CODE[self.motor.get().split()[0]]

    def pick_motor(self):
        m = self.motor_def()
        opts = [f"{d} s" for d in m.delays] + ["Electronics: deploy at apogee"]
        self.dc.configure(values=opts)
        try:
            kit = self.read_kit()
            d, _ = M.best_delay_choice(kit, m)
        except ValueError:
            d = -1
        self.delay.set("Electronics: deploy at apogee" if d < 0 else f"{d} s")
        self.fly()

    def read_kit(self):
        k = self.kit_def()
        vals = {}
        for key, lo, hi in [("mass", 1, 200000), ("dia", 5, 600), ("cd", 0.1, 2), ("chute", 0, 2000), ("angle", 0, 30), ("rail", 0.3, 20), ("wind", 0, 30)]:
            try:
                x = float(self.v[key].get())
            except ValueError:
                raise ValueError(f"{key} needs a number")
            if not lo <= x <= hi:
                raise ValueError(f"{key} must be between {lo:g} and {hi:g}")
            vals[key] = x
        kk = M.Kit(k.name, vals["mass"], vals["dia"], k.length_cm, vals["cd"], k.mount_mm, vals["chute"], k.motor, k.color,
                   rail_m=vals["rail"], drogue_cm=k.drogue_cm, main_alt_m=k.main_alt_m)
        self._launch = (vals["angle"], vals["rail"], vals["wind"])
        return kk

    def fly(self):
        try:
            kit = self.read_kit()
        except ValueError as e:
            self.warn.configure(text=str(e).capitalize() + ".")
            return
        m = self.motor_def()
        ds = self.delay.get()
        delay = -1 if ds.startswith("Elec") else float(ds.split()[0])
        ang, rail, wind = self._launch
        r = M.fly(kit, m, delay, angle_deg=ang, rail_m=rail, wind=wind)
        self.res = r
        self.renderer = ModelRenderer(kit, m, r)
        self.player.set_range(0, r.t[-1])
        self.player.playing = False
        self.player.toggle()
        self.big.configure(text=f"{r.apogee * 3.281:,.0f} ft  ·  {r.apogee:,.0f} m")
        lines = [f"{M.cert_level(m)} · {m.cls} motor · {m.avg:.0f} N average thrust · {m.burn:g} s burn",
                 f"Top speed {r.max_v * 2.237:,.0f} mph ({r.max_v:,.0f} m/s, Mach {r.max_mach:.2f})",
                 f"Peak acceleration {r.max_g:.0f} g · thrust-to-weight {r.twr:.1f}:1",
                 f"Off the rail at {r.rail_v:.0f} m/s · burnout at {r.burnout_alt * 3.281:,.0f} ft",
                 f"Apogee at T+{r.t_apogee:.1f} s · ideal delay {r.best_delay:.1f} s",
                 f"Chute out at T+{r.eject_t:.1f} s ({r.eject_alt * 3.281:,.0f} ft)" if r.eject_t else "No ejection",
                 f"Lands at {r.land_v:.1f} m/s, {abs(r.drift):,.0f} m downwind, after {r.flight_t:.0f} s"]
        self.stats.configure(text="\n".join(lines))
        self.warn.configure(text="\n".join("⚠ " + w for w in r.warnings) if r.warnings else "✓ Looks like a good, safe flight.")

    def draw(self):
        if self.renderer:
            self.view.show(self.renderer.frame(self.player.t, units=self.units.get()))

    def tick(self):
        self.player.tick()
        self.draw()


# ===================================================================== Engines tab
class EnginesTab:
    def __init__(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="  Engines & rockets  ")
        sub = ttk.Notebook(f)
        sub.pack(fill="both", expand=True)
        self.table(sub, "Rocket engines",
                   [("Engine", 150), ("Maker", 170), ("Propellant", 110), ("Thrust SL kN", 100), ("Thrust vac kN", 100),
                    ("Isp SL s", 70), ("Isp vac s", 70), ("Used on", 260), ("Notes", 260)],
                   [(e.name, e.maker, FUEL.get(e.fuel, e.fuel), f"{e.thrust_sl:,.0f}" if e.thrust_sl else "vacuum only",
                     f"{e.thrust_vac:,.0f}", f"{e.isp_sl:g}" if e.isp_sl else "—", f"{e.isp_vac:g}", e.used_on, e.note) for e in E.values()])
        rows = []
        for r in ROCKETS:
            h = sum(s.length_m for s in r.stages) + r.fairing_m
            m0 = r.payload_t + sum(s.prop_t + s.dry_t for s in r.stages) + (r.boosters.count * (r.boosters.prop_t + r.boosters.dry_t) if r.boosters else 0)
            th = sum(E[k].thrust_sl * c for k, c in r.stages[0].engines)
            if r.boosters:
                th += E[r.boosters.engine].thrust_sl * r.boosters.engines_each * r.boosters.count
            first = ", ".join(f"{c}× {E[k].name}" for k, c in r.stages[0].engines)
            if r.boosters:
                first += f" + {r.boosters.count} boosters"
            rows.append((r.name, r.maker, r.country, r.first_flight, f"{h:.0f}", f"{m0:,.0f}", f"{th:,.0f}", len(r.stages), first, f"{r.payload_t:g}"))
        self.table(sub, "Rockets",
                   [("Rocket", 150), ("Maker", 140), ("Country", 120), ("First flight", 80), ("Height m", 70), ("Liftoff t", 80),
                    ("Liftoff thrust kN", 120), ("Stages", 60), ("First stage", 280), ("Payload in sim t", 110)], rows)
        self.table(sub, "Model & HPR motors",
                   [("Motor", 90), ("Maker", 90), ("Class", 60), ("Level", 160), ("Diameter mm", 90), ("Total impulse N·s", 120),
                    ("Avg thrust N", 100), ("Peak N", 80), ("Burn s", 70), ("Type", 110), ("Delays", 110)],
                   [(m.code, m.maker, m.cls, M.cert_level(m), m.dia_mm, f"{m.impulse:g}", f"{m.avg:.0f}", f"{m.peak:g}", f"{m.burn:g}", m.kind,
                     ", ".join(str(d) for d in m.delays) or "electronics") for m in M.MOTORS])
        ttk.Label(f, text="Figures are approximate public values, rounded.", style="Muted.TLabel").pack(anchor="w", pady=(6, 0))

    def table(self, nb, title, cols, rows):
        fr = ttk.Frame(nb)
        nb.add(fr, text=f"  {title}  ")
        tv = ttk.Treeview(fr, columns=[c for c, _ in cols], show="headings")
        for c, w in cols:
            tv.heading(c, text=c)
            tv.column(c, width=w, anchor="w", stretch=True)
        for r in rows:
            tv.insert("", "end", values=r)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")


FUEL = {"kerolox": "Kerosene / LOX", "methalox": "Methane / LOX", "hydrolox": "Hydrogen / LOX", "solid": "Solid", "hypergolic": "Hypergolic"}


# ===================================================================== app
class App:
    def __init__(self, root):
        self.root = root
        root.title("Rocket Trajectory Simulator")
        root.configure(bg=BG)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1440, sw - 40)}x{min(920, sh - 80)}+10+10")
        root.minsize(980, 640)
        style(root)
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True)
        self.data_tab = None
        self.launch_tab = LaunchTab(self.nb, self)
        self.missions_tab = MissionsTab(self.nb, self)
        self.data_tab = DataTab(self.nb)
        self.data_tab.load(self.launch_tab.res)
        self.model_tab = ModelTab(self.nb, self)
        EnginesTab(self.nb)
        self.loop()

    def loop(self):
        try:
            cur = self.nb.index(self.nb.select())
            if cur == 0:
                self.launch_tab.tick()
            elif cur == 1:
                self.missions_tab.tick()
            elif cur == 3:
                self.model_tab.tick()
        except Exception:
            import traceback
            traceback.print_exc()
        self.root.after(33, self.loop)


def main():
    root = tk.Tk()
    app = App(root)
    if "--shots" in sys.argv:
        out = sys.argv[sys.argv.index("--shots") + 1]
        import os
        os.makedirs(out, exist_ok=True)
        from PIL import ImageGrab

        def grab(name):
            root.update()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(os.path.join(out, name))

        steps = []

        def at_time(rocket, t):
            def f():
                lt = app.launch_tab
                if lt.rocket.get() != rocket:
                    lt.rocket.set(rocket)
                    lt.pick()
                lt.player.playing = False
                lt.player.t = t
            return f

        plan = [
            (at_time("Falcon 9 Block 5", 72), 1500, "launch_f9_maxq.png"),
            (at_time("Falcon 9 Block 5", 160), 1200, "launch_f9_sep.png"),
            (at_time("Starship", 40), 1500, "launch_starship.png"),
            (at_time("Space Shuttle", 20), 1500, "launch_shuttle.png"),
            (lambda: (app.nb.select(1), app.missions_tab.select("CRS-7"), setattr(app.missions_tab.player, "playing", False), setattr(app.missions_tab.player, "t", 141.0)), 2000, "mission_crs7.png"),
            (lambda: (app.missions_tab.select("Apollo 13"), setattr(app.missions_tab.player, "playing", False), setattr(app.missions_tab.player, "t", 340.0)), 2000, "mission_apollo13.png"),
            (lambda: (app.missions_tab.select("Starship Flight 1"), setattr(app.missions_tab.player, "playing", False), setattr(app.missions_tab.player, "t", 185.0)), 2000, "mission_ift1.png"),
            (lambda: app.nb.select(2), 1500, "flight_data.png"),
            (lambda: (app.nb.select(3), setattr(app.model_tab.player, "playing", False), setattr(app.model_tab.player, "t", 6.0)), 1500, "model.png"),
            (lambda: app.nb.select(4), 1200, "engines.png"),
        ]
        t_acc = 2500
        for fn, wait, name in plan:
            root.after(t_acc, fn)
            t_acc += wait
            root.after(t_acc, lambda n=name: grab(n))
            t_acc += 300
        root.after(t_acc + 500, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import os
        import traceback
        log = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "rocketsim_error.log")
        with open(log, "w") as fh:
            traceback.print_exc(file=fh)
        raise
