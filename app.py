"""Rocket Trajectory Simulator — desktop app (tkinter + matplotlib)."""
import math
import sys
import tkinter as tk
from tkinter import ttk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import physics as P
from plots import TrajectoryFigure

BG = "#0b1020"
PANEL = "#141b33"
INK = "#e8ecff"
MUTED = "#9aa6d1"
ACCENT = "#ff7a3d"


def fmt_km(m):
    if m != m:
        return "—"
    if math.isinf(m):
        return "escape"
    return f"{m/1000:,.0f} km"


class App:
    def __init__(self, root):
        self.root = root
        root.title("Rocket Trajectory Simulator")
        root.configure(bg=BG)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1400, sw - 40)}x{min(880, sh - 90)}+10+10")
        root.minsize(900, 600)
        self.result = None
        self.previous = None

        st = ttk.Style()
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", background=PANEL, foreground=INK, fieldbackground="#0f1630", font=("Segoe UI", 10))
        st.configure("TFrame", background=PANEL)
        st.configure("Root.TFrame", background=BG)
        st.configure("TLabel", background=PANEL, foreground=INK)
        st.configure("Muted.TLabel", foreground=MUTED)
        st.configure("H.TLabel", font=("Segoe UI Semibold", 11), foreground=ACCENT)
        st.configure("Big.TLabel", font=("Segoe UI Semibold", 15))
        st.configure("TEntry", foreground=INK, insertcolor=INK)
        st.configure("TCheckbutton", background=PANEL, foreground=INK)
        st.configure("TRadiobutton", background=PANEL, foreground=INK)
        st.configure("Go.TButton", font=("Segoe UI Semibold", 12), background=ACCENT, foreground="#1a0b02", padding=8)
        st.map("Go.TButton", background=[("active", "#ff9a66")])
        st.configure("TButton", background="#24305a", foreground=INK, padding=5)
        st.map("TButton", background=[("active", "#2f3d73")])
        st.configure("TCombobox", fieldbackground="#0f1630", foreground=INK, arrowcolor=INK)
        st.map("TCombobox", fieldbackground=[("readonly", "#0f1630")], foreground=[("readonly", INK)],
               selectbackground=[("readonly", "#0f1630")], selectforeground=[("readonly", INK)])
        root.option_add("*TCombobox*Listbox.background", "#0f1630")
        root.option_add("*TCombobox*Listbox.foreground", INK)
        st.configure("TCheckbutton", indicatorbackground="#0f1630", indicatorforeground=ACCENT)
        st.configure("TRadiobutton", indicatorbackground="#0f1630", indicatorforeground=ACCENT)
        st.map("TCheckbutton", background=[("active", PANEL)])
        st.map("TRadiobutton", background=[("active", PANEL)])
        st.configure("Horizontal.TScale", background=PANEL)

        outer = ttk.Frame(root, style="Root.TFrame")
        outer.pack(fill="both", expand=True)
        left = ttk.Frame(outer, padding=12)
        left.pack(side="left", fill="y")
        right = ttk.Frame(outer, style="Root.TFrame")
        right.pack(side="left", fill="both", expand=True)

        self.build_controls(left)
        self.build_view(right)
        self.load_preset(list(P.PRESETS)[1])
        self.launch()

    # ---------- controls ----------
    def num(self, parent, row, col, label, var, width=7, tip=None):
        ttk.Label(parent, text=label, style="Muted.TLabel").grid(row=row, column=col, sticky="w", pady=2)
        e = ttk.Entry(parent, textvariable=var, width=width)
        e.grid(row=row, column=col + 1, sticky="w", padx=(4, 10), pady=2)
        e.bind("<Return>", lambda _e: self.launch())
        return e

    def build_controls(self, f):
        ttk.Label(f, text="Rocket Trajectory Simulator", style="Big.TLabel").pack(anchor="w")
        ttk.Label(f, text="Design a rocket, pick a flight plan, launch.", style="Muted.TLabel").pack(anchor="w", pady=(0, 8))

        ttk.Label(f, text="Preset", style="H.TLabel").pack(anchor="w")
        self.preset = tk.StringVar()
        cb = ttk.Combobox(f, textvariable=self.preset, values=list(P.PRESETS), state="readonly", width=34)
        cb.pack(anchor="w", pady=(2, 10))
        cb.bind("<<ComboboxSelected>>", lambda _e: (self.load_preset(self.preset.get()), self.launch()))

        ttk.Label(f, text="Stages (bottom first)", style="H.TLabel").pack(anchor="w")
        g = ttk.Frame(f)
        g.pack(anchor="w", pady=(2, 4))
        for c, h in enumerate(["", "Use", "Empty t", "Fuel t", "Thrust kN", "Isp s"]):
            ttk.Label(g, text=h, style="Muted.TLabel").grid(row=0, column=c, padx=2, sticky="w")
        self.stage_vars = []
        for i in range(3):
            use = tk.BooleanVar(value=True)
            vs = [tk.StringVar() for _ in range(4)]
            ttk.Label(g, text=f"Stage {i+1}").grid(row=i + 1, column=0, sticky="w")
            ttk.Checkbutton(g, variable=use).grid(row=i + 1, column=1)
            for j, v in enumerate(vs):
                e = ttk.Entry(g, textvariable=v, width=8)
                e.grid(row=i + 1, column=2 + j, padx=2, pady=2)
                e.bind("<Return>", lambda _e: self.launch())
            self.stage_vars.append((use, vs))

        g2 = ttk.Frame(f)
        g2.pack(anchor="w", pady=(4, 10))
        self.payload = tk.StringVar()
        self.diam = tk.StringVar()
        self.cd = tk.StringVar()
        self.num(g2, 0, 0, "Payload t", self.payload)
        self.num(g2, 0, 2, "Width m", self.diam)
        self.num(g2, 1, 0, "Drag coef.", self.cd)
        self.dv_label = ttk.Label(g2, text="", style="Muted.TLabel")
        self.dv_label.grid(row=1, column=2, columnspan=2, sticky="w")

        ttk.Label(f, text="Flight plan", style="H.TLabel").pack(anchor="w")
        g3 = ttk.Frame(f)
        g3.pack(anchor="w", pady=(2, 4))
        self.guidance = tk.StringVar(value="program")
        ttk.Radiobutton(g3, text="Pitch program (autopilot)", variable=self.guidance, value="program",
                        command=self.sync_guidance).grid(row=0, column=0, columnspan=4, sticky="w")
        self.lv = {k: tk.StringVar() for k in
                   ["turn_start_km", "turn_end_km", "end_pitch_deg", "turn_shape", "turn_speed", "kick_deg",
                    "target_orbit_km", "coast_hours"]}
        self.prog_entries = [
            self.num(g3, 1, 0, "Lean from km", self.lv["turn_start_km"]),
            self.num(g3, 1, 2, "to km", self.lv["turn_end_km"]),
            self.num(g3, 2, 0, "Lean angle °", self.lv["end_pitch_deg"]),
            self.num(g3, 2, 2, "Curve", self.lv["turn_shape"]),
        ]
        ttk.Radiobutton(g3, text="Gravity turn (kick, then follow the airflow)", variable=self.guidance,
                        value="gravity", command=self.sync_guidance).grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        self.grav_entries = [
            self.num(g3, 4, 0, "Kick at m/s", self.lv["turn_speed"]),
            self.num(g3, 4, 2, "Kick °", self.lv["kick_deg"]),
        ]
        g4 = ttk.Frame(f)
        g4.pack(anchor="w", pady=(6, 10))
        self.num(g4, 0, 0, "Stop engines at orbit km", self.lv["target_orbit_km"])
        ttk.Label(g4, text="0 = burn all fuel", style="Muted.TLabel").grid(row=0, column=2, sticky="w")
        self.num(g4, 1, 0, "Keep watching (hours)", self.lv["coast_hours"])
        self.spin = tk.BooleanVar(value=True)
        ttk.Checkbutton(g4, text="Launch east (use Earth's spin, +408 m/s)", variable=self.spin).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

        b = ttk.Frame(f)
        b.pack(anchor="w", fill="x", pady=(4, 6))
        ttk.Button(b, text="🚀  Launch", style="Go.TButton", command=self.launch).pack(side="left")
        self.compare = tk.BooleanVar(value=True)
        ttk.Checkbutton(b, text="Show last flight", variable=self.compare, command=self.redraw).pack(side="left", padx=10)

        self.error = ttk.Label(f, text="", foreground="#ff6b6b", wraplength=380)
        self.error.pack(anchor="w")

        ttk.Label(f, text="Flight log", style="H.TLabel").pack(anchor="w", pady=(6, 0))
        self.log = tk.Text(f, height=10, width=48, bg="#0f1630", fg=INK, relief="flat", font=("Consolas", 9),
                           highlightthickness=0, wrap="word")
        self.log.pack(anchor="w", fill="both", expand=True, pady=(2, 0))

    def sync_guidance(self):
        prog = self.guidance.get() == "program"
        for e in self.prog_entries:
            e.state(["!disabled"] if prog else ["disabled"])
        for e in self.grav_entries:
            e.state(["disabled"] if prog else ["!disabled"])

    def load_preset(self, name):
        self.preset.set(name)
        rocket, launch = P.PRESETS[name]
        for i, (use, vs) in enumerate(self.stage_vars):
            if i < len(rocket.stages):
                s = rocket.stages[i]
                use.set(True)
                for v, val in zip(vs, [s.dry_t, s.fuel_t, s.thrust_kn, s.isp_s]):
                    v.set(f"{val:g}")
            else:
                use.set(False)
                for v in vs:
                    v.set("")
        self.payload.set(f"{rocket.payload_t:g}")
        self.diam.set(f"{rocket.diameter_m:g}")
        self.cd.set(f"{rocket.cd:g}")
        self.guidance.set(launch.guidance)
        for k, v in self.lv.items():
            v.set(f"{getattr(launch, k):g}")
        self.spin.set(launch.spin_boost)
        self.sync_guidance()

    def read_inputs(self):
        def f(v, name, lo=None, hi=None):
            try:
                x = float(v.get())
            except ValueError:
                raise ValueError(f"{name} needs a number.")
            if lo is not None and x < lo or hi is not None and x > hi:
                raise ValueError(f"{name} must be between {lo:g} and {hi:g}.")
            return x

        stages = []
        for i, (use, vs) in enumerate(self.stage_vars):
            if not use.get():
                continue
            n = f"Stage {i+1}"
            stages.append(P.Stage(n, f(vs[0], n + " empty mass", 0.001, 1e5), f(vs[1], n + " fuel", 0, 1e5),
                                  f(vs[2], n + " thrust", 0.001, 1e6), f(vs[3], n + " Isp", 10, 1000)))
        if not stages:
            raise ValueError("Turn on at least one stage.")
        rocket = P.Rocket(stages, f(self.payload, "Payload", 0, 1e5), f(self.diam, "Width", 0.01, 100),
                          f(self.cd, "Drag coefficient", 0, 5))
        lv = self.lv
        launch = P.Launch(
            guidance=self.guidance.get(),
            turn_start_km=f(lv["turn_start_km"], "Lean start", 0, 500),
            turn_end_km=f(lv["turn_end_km"], "Lean end", 0.1, 1000),
            end_pitch_deg=f(lv["end_pitch_deg"], "Lean angle", 0, 90),
            turn_shape=f(lv["turn_shape"], "Curve", 0.1, 5),
            turn_speed=f(lv["turn_speed"], "Kick speed", 1, 2000),
            kick_deg=f(lv["kick_deg"], "Kick angle", 0, 45),
            target_orbit_km=f(lv["target_orbit_km"], "Target orbit", 0, 100000),
            coast_hours=f(lv["coast_hours"], "Watch time", 0, 48),
            spin_boost=self.spin.get(),
        )
        return rocket, launch

    # ---------- view ----------
    def build_view(self, f):
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x", padx=14, pady=(12, 4))
        self.outcome = tk.Label(top, text="", bg=BG, fg=INK, font=("Segoe UI Semibold", 20), anchor="w")
        self.outcome.pack(anchor="w")
        self.stats = tk.Frame(top, bg=BG)
        self.stats.pack(anchor="w", fill="x", pady=(4, 0))
        self.stat_labels = {}
        for i, k in enumerate(["Highest point", "Lowest orbit point", "Top speed", "Burn time", "Max-Q", "Max g", "Rocket Δv"]):
            box = tk.Frame(self.stats, bg=BG)
            box.grid(row=i // 4, column=i % 4, sticky="w", padx=(0, 26), pady=(0, 2))
            tk.Label(box, text=k, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
            lab = tk.Label(box, text="—", bg=BG, fg=INK, font=("Segoe UI Semibold", 14))
            lab.pack(anchor="w")
            self.stat_labels[k] = lab

        self.fig = TrajectoryFigure()
        self.canvas = FigureCanvasTkAgg(self.fig.fig, master=f)
        self.canvas.get_tk_widget().configure(bg=BG, highlightthickness=0)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=6)

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", padx=14, pady=(2, 10))
        self.play_btn = ttk.Button(bar, text="▶ Replay", command=self.toggle_play, width=10)
        self.play_btn.pack(side="left")
        self.tvar = tk.DoubleVar(value=1.0)
        self.slider = ttk.Scale(bar, from_=0, to=1, variable=self.tvar, command=lambda _v: self.scrub())
        self.slider.pack(side="left", fill="x", expand=True, padx=10)
        self.tele = tk.Label(bar, text="", bg=BG, fg=INK, font=("Consolas", 10), width=62, anchor="w")
        self.tele.pack(side="left")
        self.playing = False

    # ---------- actions ----------
    def launch(self):
        try:
            rocket, launch = self.read_inputs()
        except ValueError as e:
            self.error.configure(text=str(e))
            return
        self.error.configure(text="")
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        res = P.simulate(rocket, launch)
        self.root.configure(cursor="")
        if self.result is not None:
            self.previous = self.result
        self.result = res
        self.dv_label.configure(text=f"Δv  {res.delta_v:,.0f} m/s")
        self.show_result()
        self.tvar.set(0.0)
        self.playing = False
        self.toggle_play()

    def show_result(self):
        r = self.result
        text, color = {
            "orbit": ("In orbit!", "#7CF29A"),
            "escape": ("Escaped Earth's gravity", "#7FD6FF"),
            "suborbital": ("Up and back down (suborbital)", "#FFD166"),
            "crash": ("Fell back to Earth", "#FF7A6B"),
        }[r.outcome]
        if r.outcome == "crash":
            text += f" — {abs(r.downrange[-1])/1000:,.0f} km downrange"
        if r.outcome == "orbit" and r.apoapsis > 2_000_000:
            text = "In a long, stretched orbit"
        self.outcome.configure(text=text, fg=color)
        peak = max(r.alt) if r.outcome != "orbit" else r.apoapsis
        vals = {
            "Highest point": fmt_km(peak),
            "Lowest orbit point": fmt_km(r.periapsis) if r.outcome in ("orbit", "escape") else "—",
            "Top speed": f"{max(r.speed):,.0f} m/s",
            "Burn time": f"{r.burnout_t:,.0f} s" if r.burnout_t else "—",
            "Max-Q": f"{r.max_q/1000:,.1f} kPa",
            "Max g": f"{r.max_g:.1f} g",
            "Rocket Δv": f"{r.delta_v:,.0f} m/s",
        }
        for k, v in vals.items():
            self.stat_labels[k].configure(text=v)
        self.log.delete("1.0", "end")
        for t, e in r.events:
            self.log.insert("end", f"T+{fmt_t(t):>9}  {e}\n")
        self.log.insert("end", f"\nMax-Q {r.max_q/1000:.1f} kPa at T+{fmt_t(r.max_q_t)}\n")
        if r.burnout_t:
            self.log.insert("end", f"Engines off at {r.burnout_speed:,.0f} m/s\n")
        self.redraw()

    def redraw(self):
        prev = self.previous if self.compare.get() else None
        self.fig.draw(self.result, prev)
        self.scrub()

    def scrub(self):
        r = self.result
        if not r:
            return
        tmax = r.t[-1]
        tt = self.tvar.get() * tmax
        # index by time (samples are not evenly spaced)
        lo, hi = 0, len(r.t) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if r.t[mid] < tt:
                lo = mid + 1
            else:
                hi = mid
        i = lo
        self.fig.mark(r, i)
        self.canvas.draw_idle()
        stage = "coasting" if r.stage[i] < 0 else f"stage {r.stage[i]+1}"
        self.tele.configure(text=f"T+{fmt_t(r.t[i]):>9}  alt {r.alt[i]/1000:8,.1f} km  "
                                 f"speed {r.speed[i]:7,.0f} m/s  {stage}")

    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.configure(text="❚❚ Pause" if self.playing else "▶ Replay")
        if self.playing:
            if self.tvar.get() >= 0.999:
                self.tvar.set(0.0)
            self.tick()

    def tick(self):
        if not self.playing:
            return
        r = self.result
        # play the powered flight slowly, the coast faster
        tt = self.tvar.get() * r.t[-1]
        span = r.t[-1]
        step = (span / 900) if tt < (r.burnout_t or span) * 1.05 else (span / 220)
        v = min(1.0, self.tvar.get() + step / span)
        self.tvar.set(v)
        self.scrub()
        if v >= 1.0:
            self.playing = False
            self.play_btn.configure(text="▶ Replay")
            return
        self.root.after(30, self.tick)


def fmt_t(s):
    s = int(round(s))
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except tk.TclError:
        pass
    app = App(root)
    if "--screenshot" in sys.argv:
        out = sys.argv[sys.argv.index("--screenshot") + 1]

        def snap():
            from PIL import ImageGrab
            root.update()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            w, h = root.winfo_width(), root.winfo_height()
            ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(out)
            root.destroy()
        app.playing = False
        app.tvar.set(0.35)
        app.scrub()
        root.after(2500, snap)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import os, traceback
        log = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "rocketsim_error.log")
        with open(log, "w") as fh:
            traceback.print_exc(file=fh)
        raise
