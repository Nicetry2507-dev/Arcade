"""Creature Lab: design creatures, train their brains with evolution or deep learning,
and talk it over with an AI coach."""
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

import numpy as np

import sim
import rl
import coach
import view

BG = "#0b0f1d"
PANEL = "#121829"
FIELD = "#0d1222"
INK = "#e9edf7"
MUTED = "#8f9ab5"
ACCENT = "#ffb84d"
COLORS = ["#5ad1ff", "#ffb84d", "#ff6fa8", "#7ef29a", "#c79bff", "#ff7a5c", "#f2f26b"]
WW, WH = 1000, 560     # world render size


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
    st.configure("Muted.TLabel", foreground=MUTED)
    st.configure("H.TLabel", foreground=ACCENT, font=("Segoe UI Semibold", 10))
    st.configure("Title.TLabel", font=("Segoe UI Semibold", 18))
    st.configure("Warn.TLabel", foreground="#ff9a7a")
    st.configure("TButton", background="#222c45", foreground=INK, padding=(10, 5), borderwidth=0)
    st.map("TButton", background=[("active", "#2d3a5c"), ("disabled", "#181f33")], foreground=[("disabled", "#56607a")])
    st.configure("Go.TButton", background=ACCENT, foreground="#201200", font=("Segoe UI Semibold", 11), padding=(14, 7))
    st.map("Go.TButton", background=[("active", "#ffcb7a")])
    st.configure("On.TButton", background=INK, foreground=BG, padding=(7, 4))
    st.configure("Small.TButton", padding=(7, 4))
    st.configure("TCombobox", fieldbackground=FIELD, foreground=INK, arrowcolor=INK, background="#222c45")
    st.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", INK)],
           selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", INK)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    st.configure("TEntry", fieldbackground=FIELD, foreground=INK, insertcolor=INK)
    st.configure("TSpinbox", fieldbackground=FIELD, foreground=INK, arrowcolor=INK, background="#222c45")
    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=PANEL, foreground=INK, indicatorbackground=FIELD, indicatorforeground=ACCENT)
        st.map(w, background=[("active", PANEL)])


class ImageView(tk.Label):
    """Shows a PIL image scaled to fit; remembers the mapping so clicks land in image coordinates."""
    def __init__(self, parent, aspect, bg=BG):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0, width=200, height=120)
        self.aspect = aspect
        self.photo = None
        self.geom = (0, 0, 1.0)

    def show(self, img):
        lw, lh = max(50, self.winfo_width()), max(50, self.winfo_height())
        w, h = lw, lh
        if w / h > self.aspect:
            w = int(h * self.aspect)
        else:
            h = int(w / self.aspect)
        self.geom = ((lw - w) / 2, (lh - h) / 2, w / img.width)
        if (w, h) != img.size:
            img = img.resize((w, h), Image.BILINEAR)
        self.photo = ImageTk.PhotoImage(img)
        self.configure(image=self.photo)

    def to_image(self, ex, ey):
        ox, oy, s = self.geom
        return (ex - ox) / s, (ey - oy) / s


class Trainer:
    """Runs training in a background thread and hands finished replays to the UI."""
    def __init__(self):
        self.model = None
        self.lock = threading.Lock()
        self.running = False
        self.want_replay = True
        self.out = queue.Queue()
        self.stop = False
        self.error = None
        self.watch_each = False
        self.t = threading.Thread(target=self._loop, daemon=True)
        self.t.start()

    def set_model(self, model):
        # no lock: the worker checks after each step whether its model is still the current one
        self.model = model
        self.want_replay = True
        while not self.out.empty():
            try:
                self.out.get_nowait()
            except queue.Empty:
                break

    def _loop(self):
        while not self.stop:
            m = self.model
            if m is None or not self.running:
                if m is not None and self.want_replay:
                    self._make_replay(m)
                time.sleep(0.05)
                continue
            try:
                if self.watch_each and not self.out.empty():
                    time.sleep(0.05)      # wait until the screen has shown the last generation
                    continue
                m.step()
                if m is not self.model:
                    continue
                if self.watch_each:
                    self.want_replay = True
                self._make_replay(m)
            except Exception as e:  # keep the app alive, show the problem
                import traceback
                self.error = traceback.format_exc()
                self.running = False

    def _make_replay(self, m):
        if not self.want_replay or m is not self.model:
            return
        self.want_replay = False
        fit, frames, layers, brain = m.replay(8)
        if m is self.model:
            self.out.put({"model": m, "gen": m.gen, "frames": frames, "layers": layers, "brain": brain,
                          "fit": float(fit[0]), "history": list(m.history), "best": m.best_ever})


class App:
    def __init__(self, root):
        self.root = root
        root.title("Creature Lab")
        root.configure(bg=BG)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1500, sw - 40)}x{min(920, sh - 80)}+10+10")
        root.minsize(1100, 680)
        style(root)
        self.cfg = coach.load_config()
        self.body = sim.PRESETS[3]
        self.challenge = "Run"
        self.trainer = Trainer()
        self.rep = None
        self.idx = 0.0
        self.speed = 1.0
        self.editing = False
        self.edit_body = None
        self.sel = None
        self.drag = None
        self.chat = []
        self.pending_design = None
        self.chart_cache = None
        self.cam = None
        self.scale = None
        self.contacts = []

        outer = ttk.Frame(root, style="Dark.TFrame")
        outer.pack(fill="both", expand=True)
        self.left = ttk.Frame(outer, padding=12, width=290)
        self.left.pack(side="left", fill="y")
        self.left.pack_propagate(False)
        center = ttk.Frame(outer, style="Dark.TFrame")
        center.pack(side="left", fill="both", expand=True)
        right = ttk.Frame(outer, padding=(8, 8), width=420)
        right.pack(side="left", fill="y")
        right.pack_propagate(False)
        self._build_left(self.left)
        self._build_center(center)
        self._build_right(right)
        self.reset_model()
        self.trainer.running = True
        self._sync_train_btn()
        self.loop()

    # ------------------------------------------------------------------ layout
    def _build_left(self, f):
        ttk.Label(f, text="Creature Lab", style="Title.TLabel").pack(anchor="w")
        ttk.Label(f, text="Build a creature. Watch an AI learn to move it.", style="Muted.TLabel", wraplength=260).pack(anchor="w", pady=(0, 10))
        ttk.Label(f, text="CREATURE", style="H.TLabel").pack(anchor="w")
        self.body_var = tk.StringVar(value=self.body.name)
        self.body_cb = ttk.Combobox(f, textvariable=self.body_var, state="readonly", width=28,
                                    values=[b.name for b in sim.PRESETS])
        self.body_cb.pack(anchor="w", pady=(2, 4))
        self.body_cb.bind("<<ComboboxSelected>>", lambda e: self.pick_body())
        r = ttk.Frame(f)
        r.pack(anchor="w", pady=(0, 10))
        self.edit_btn = ttk.Button(r, text="✎ Edit body", command=self.toggle_edit)
        self.edit_btn.pack(side="left")
        ttk.Button(r, text="🎨", width=3, command=self.next_color).pack(side="left", padx=4)

        self.edit_frame = ttk.Frame(f)
        self.tool = tk.StringVar(value="node")
        for v, t in [("node", "Joints"), ("bone", "Bones"), ("muscle", "Muscles")]:
            ttk.Radiobutton(self.edit_frame, text=t, value=v, variable=self.tool, command=self.redraw_editor).pack(side="left")
        ttk.Button(self.edit_frame, text="Clear", style="Small.TButton", command=self.clear_body).pack(side="left", padx=6)

        ttk.Label(f, text="CHALLENGE", style="H.TLabel").pack(anchor="w")
        self.ch_var = tk.StringVar(value=self.challenge)
        cb = ttk.Combobox(f, textvariable=self.ch_var, state="readonly", width=28, values=list(sim.CHALLENGES))
        cb.pack(anchor="w", pady=(2, 2))
        cb.bind("<<ComboboxSelected>>", lambda e: self.pick_challenge())
        self.ch_desc = ttk.Label(f, text=sim.CHALLENGES[self.challenge], style="Muted.TLabel", wraplength=260)
        self.ch_desc.pack(anchor="w", pady=(0, 10))

        ttk.Label(f, text="HOW IT LEARNS", style="H.TLabel").pack(anchor="w")
        self.method = tk.StringVar(value="Deep learning")
        ttk.Radiobutton(f, text="Deep learning (PPO, backprop)", value="Deep learning", variable=self.method,
                        command=self.method_changed).pack(anchor="w")
        ttk.Radiobutton(f, text="Evolution (genetic algorithm)", value="Evolution", variable=self.method,
                        command=self.method_changed).pack(anchor="w")
        self.method_desc = ttk.Label(f, text="", style="Muted.TLabel", wraplength=260, justify="left")
        self.method_desc.pack(anchor="w", pady=(2, 6))
        g = ttk.Frame(f)
        g.pack(anchor="w", fill="x")
        self.eyes = tk.BooleanVar(value=True)
        self.memory = tk.BooleanVar(value=True)
        ttk.Checkbutton(g, text="Eyes (see the ground ahead)", variable=self.eyes, command=self.reset_model).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(g, text="Memory", variable=self.memory, command=self.reset_model).grid(row=1, column=0, columnspan=2, sticky="w")
        self.size_var = tk.StringVar(value="64")
        self.pop_var = tk.StringVar(value="32")
        self.size_lab = ttk.Label(g, text="Brain size", style="Muted.TLabel")
        self.size_lab.grid(row=2, column=0, sticky="w", pady=3)
        self.size_sp = ttk.Spinbox(g, textvariable=self.size_var, width=6, from_=4, to=128, increment=4, command=self.reset_model)
        self.size_sp.grid(row=2, column=1, sticky="w")
        self.pop_lab = ttk.Label(g, text="Copies learning", style="Muted.TLabel")
        self.pop_lab.grid(row=3, column=0, sticky="w", pady=3)
        self.pop_sp = ttk.Spinbox(g, textvariable=self.pop_var, width=6, from_=8, to=200, increment=8, command=self.reset_model)
        self.pop_sp.grid(row=3, column=1, sticky="w")
        for sp in (self.size_sp, self.pop_sp):
            sp.bind("<Return>", lambda e: self.reset_model())

        b = ttk.Frame(f)
        b.pack(anchor="w", pady=(12, 4))
        self.train_btn = ttk.Button(b, text="❚❚  Pause", style="Go.TButton", command=self.toggle_train, width=11)
        self.train_btn.pack(side="left")
        ttk.Button(b, text="⟲ Start over", command=self.reset_model).pack(side="left", padx=6)
        b2 = ttk.Frame(f)
        b2.pack(anchor="w", pady=(4, 8))
        ttk.Button(b2, text="Save creature…", command=self.save).pack(side="left")
        ttk.Button(b2, text="Load…", command=self.load).pack(side="left", padx=6)
        self.status = ttk.Label(f, text="", style="Muted.TLabel", wraplength=260, justify="left")
        self.status.pack(anchor="w", pady=(4, 0))
        self.method_changed(reset=False)

    def _build_center(self, f):
        self.world = ImageView(f, WW / WH)
        self.world.pack(fill="both", expand=True, padx=6, pady=(8, 4))
        self.world.bind("<ButtonPress-1>", self.on_press)
        self.world.bind("<B1-Motion>", self.on_drag)
        self.world.bind("<ButtonRelease-1>", self.on_release)
        self.world.bind("<ButtonPress-3>", self.on_right)
        bar = ttk.Frame(f, style="Dark.TFrame")
        bar.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Label(bar, text="Replay speed", background=BG, foreground=MUTED).pack(side="left", padx=(0, 6))
        self.sbtn = {}
        for s in (0.25, 0.5, 1, 2, 4):
            bt = ttk.Button(bar, text=f"{s:g}×", width=4, style="Small.TButton", command=lambda s=s: self.set_speed(s))
            bt.pack(side="left", padx=1)
            self.sbtn[s] = bt
        self.set_speed(2)
        self.watch_each = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Show every generation", variable=self.watch_each).pack(side="left", padx=(14, 6))
        self.show_rivals = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Show rivals", variable=self.show_rivals).pack(side="left", padx=6)
        self.show_trails = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Footprints & trails", variable=self.show_trails).pack(side="left", padx=6)

    def _build_right(self, f):
        self.brain_view = ImageView(f, 440 / 330, bg=PANEL)
        self.brain_view.configure(height=300)
        self.brain_view.pack(fill="x")
        self.chart_view = ImageView(f, 440 / 190, bg=PANEL)
        self.chart_view.configure(height=170)
        self.chart_view.pack(fill="x", pady=(6, 6))
        head = ttk.Frame(f)
        head.pack(fill="x")
        ttk.Label(head, text="AI COACH", style="H.TLabel").pack(side="left")
        ttk.Button(head, text="⚙ API key", style="Small.TButton", command=self.settings).pack(side="right")
        self.chat_box = tk.Text(f, bg=FIELD, fg=INK, relief="flat", wrap="word", font=("Segoe UI", 10), height=8,
                                highlightthickness=0, padx=8, pady=6)
        self.chat_box.pack(fill="both", expand=True, pady=(4, 4))
        self.chat_box.tag_configure("you", foreground=ACCENT, font=("Segoe UI Semibold", 10))
        self.chat_box.tag_configure("coach", foreground="#7fd6ff", font=("Segoe UI Semibold", 10))
        self.chat_box.tag_configure("note", foreground=MUTED)
        self.chat_box.configure(state="disabled")
        q = ttk.Frame(f)
        q.pack(fill="x")
        for t in ("Why does it move like that?", "How can it go faster?", "Design me a new creature"):
            ttk.Button(q, text=t, style="Small.TButton", command=lambda t=t: self.send(t)).pack(side="left", padx=(0, 4), pady=(0, 4))
        e = ttk.Frame(f)
        e.pack(fill="x")
        self.ask_var = tk.StringVar()
        ent = ttk.Entry(e, textvariable=self.ask_var)
        ent.pack(side="left", fill="x", expand=True)
        ent.bind("<Return>", lambda ev: self.send())
        ttk.Button(e, text="Send", command=self.send).pack(side="left", padx=(6, 0))
        self.load_design_btn = ttk.Button(f, text="⬇ Load this design", command=self.load_design, state="disabled")
        self.load_design_btn.pack(anchor="w", pady=(6, 0))
        self.say("note", "Ask the coach anything about your creature, how its brain learns, or ask it to design a new body. "
                         "It uses Claude through your own API key (⚙)." + ("" if self.cfg.get("api_key") else " No key added yet."))

    # ------------------------------------------------------------------ model management
    def int_of(self, var, lo, hi, default):
        try:
            return max(lo, min(hi, int(float(var.get()))))
        except ValueError:
            return default

    def method_changed(self, reset=True):
        deep = self.method.get() == "Deep learning"
        if deep:
            self.size_var.set("64")
            self.pop_var.set("32")
            self.size_lab.configure(text="Neurons per layer")
            self.pop_lab.configure(text="Copies practising")
            self.method_desc.configure(text="One brain, many copies practising. It earns a reward for every bit of progress "
                                            "and adjusts its 2-layer network by gradient descent.")
        else:
            self.size_var.set("12")
            self.pop_var.set("80")
            self.size_lab.configure(text="Hidden neurons")
            self.pop_lab.configure(text="Population")
            self.method_desc.configure(text="Many different brains compete. The best breed, with random mutations, "
                                            "and the next generation tries again.")
        if reset:
            self.reset_model()

    def reset_model(self, brain_json=None):
        deep = self.method.get() == "Deep learning"
        if deep:
            s = rl.RLSettings(envs=self.int_of(self.pop_var, 4, 128, 32), hidden=self.int_of(self.size_var, 8, 128, 64),
                              eyes=self.eyes.get(), memory=self.memory.get())
            model = rl.PPO.from_json(self.body, self.challenge, brain_json, s) if brain_json else rl.PPO(self.body, self.challenge, s)
        else:
            s = sim.Settings(pop=self.int_of(self.pop_var, 10, 300, 80), hidden=self.int_of(self.size_var, 2, 48, 12),
                             eyes=self.eyes.get(), memory=self.memory.get())
            model = sim.seeded_evolution(self.body, self.challenge, brain_json, s) if brain_json else sim.Evolution(self.body, self.challenge, s)
        self.trainer.set_model(model)
        self.rep = None
        self.idx = 0
        self.chart_cache = None

    def pick_body(self):
        b = next((x for x in sim.PRESETS if x.name == self.body_var.get()), None)
        if b:
            self.body = b
            self.reset_model()

    def pick_challenge(self):
        self.challenge = self.ch_var.get()
        self.ch_desc.configure(text=sim.CHALLENGES[self.challenge])
        self.reset_model()

    def next_color(self):
        i = (COLORS.index(self.body.color) + 1) % len(COLORS) if self.body.color in COLORS else 0
        self.body = sim.Body(self.body.name, self.body.nodes, self.body.bones, self.body.muscles, COLORS[i])
        if self.editing:
            self.edit_body.color = COLORS[i]
        else:
            m = self.trainer.model
            if m is not None:
                m.body = self.body

    def toggle_train(self):
        self.trainer.running = not self.trainer.running
        self._sync_train_btn()

    def _sync_train_btn(self):
        self.train_btn.configure(text="❚❚  Pause" if self.trainer.running else "▶  Train")

    def set_speed(self, s):
        self.speed = s
        for k, b in self.sbtn.items():
            b.configure(style="On.TButton" if k == s else "Small.TButton")

    # ------------------------------------------------------------------ editor
    def toggle_edit(self):
        if not self.editing:
            self.editing = True
            self.was_running = self.trainer.running
            self.trainer.running = False
            self.edit_body = sim.Body("Custom", list(self.body.nodes), list(self.body.bones), list(self.body.muscles), self.body.color)
            self.edit_btn.configure(text="✓ Done editing")
            self.edit_frame.pack(anchor="w", pady=(0, 10), after=self.edit_btn.master)
            self.sel = None
            self.redraw_editor()
        else:
            probs = self.edit_body.problems()
            if probs:
                messagebox.showwarning("Creature Lab", "This creature " + ", and ".join(probs) + ".")
                return
            self.editing = False
            self.edit_frame.pack_forget()
            self.edit_btn.configure(text="✎ Edit body")
            self.set_body(self.edit_body)
            self.trainer.running = True
            self._sync_train_btn()

    def set_body(self, body):
        self.body = body
        names = [b.name for b in sim.PRESETS]
        if body.name not in names:
            self.body_cb.configure(values=names + [body.name])
        self.body_var.set(body.name)
        self.reset_model()

    def clear_body(self):
        self.edit_body = sim.Body("Custom", [], [], [], self.edit_body.color)
        self.sel = None
        self.redraw_editor()

    def redraw_editor(self):
        if self.editing:
            self.world.show(view.draw_editor(WW, WH, self.edit_body, sel=self.sel, mode=self.tool.get()))

    def node_at(self, x, y):
        b = self.edit_body
        for i, p in enumerate(b.nodes):
            sx, sy = WW * 0.3 + p[0] * 200, WH * 0.82 - p[1] * 200
            if (sx - x) ** 2 + (sy - y) ** 2 < 16 ** 2:
                return i
        return None

    def on_press(self, e):
        if not self.editing:
            return
        x, y = self.world.to_image(e.x, e.y)
        hit = self.node_at(x, y)
        b = self.edit_body
        mode = self.tool.get()
        if mode == "node":
            if hit is None:
                if len(b.nodes) >= 24:
                    return
                b.nodes.append(view.editor_to_world(WW, WH, x, y))
                self.drag = len(b.nodes) - 1
            else:
                self.drag = hit
        else:
            if hit is None:
                self.sel = None
            elif self.sel is None:
                self.sel = hit
            elif hit != self.sel:
                pair = (self.sel, hit)
                links = b.bones if mode == "bone" else b.muscles
                other = b.muscles if mode == "bone" else b.bones
                for L in (links, other):
                    for q in list(L):
                        if set(q) == set(pair):
                            L.remove(q)
                links.append(pair)
                self.sel = hit
        self.redraw_editor()

    def on_drag(self, e):
        if self.editing and self.drag is not None:
            x, y = self.world.to_image(e.x, e.y)
            self.edit_body.nodes[self.drag] = view.editor_to_world(WW, WH, x, y)
            self.redraw_editor()

    def on_release(self, e):
        self.drag = None

    def on_right(self, e):
        if not self.editing:
            return
        x, y = self.world.to_image(e.x, e.y)
        hit = self.node_at(x, y)
        if hit is None:
            return
        b = self.edit_body

        def fix(L):
            out = []
            for a, c in L:
                if hit in (a, c):
                    continue
                out.append((a - (a > hit), c - (c > hit)))
            return out
        b.nodes.pop(hit)
        b.bones, b.muscles = fix(b.bones), fix(b.muscles)
        self.sel = None
        self.redraw_editor()

    # ------------------------------------------------------------------ save / load
    def save(self):
        m = self.trainer.model
        if m is None or m.best_brain is None:
            messagebox.showinfo("Creature Lab", "Train for at least one generation first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".creature.json", initialfile=f"{self.body.name}.creature.json",
                                            filetypes=[("Creature", "*.creature.json"), ("JSON", "*.json")])
        if path:
            sim.save_creature(path, self.body, m.best_brain, self.challenge,
                              {"method": m.method, "generation": m.gen, "best": m.best_ever, "eyes": self.eyes.get(), "memory": self.memory.get()})
            self.status.configure(text=f"Saved to {os.path.basename(path)}")

    def load(self):
        path = filedialog.askopenfilename(filetypes=[("Creature", "*.creature.json *.json")])
        if not path:
            return
        try:
            body, brain, ch, meta = sim.load_creature(path)
        except Exception as e:
            messagebox.showerror("Creature Lab", f"Couldn't read that file: {e}")
            return
        self.ch_var.set(ch)
        self.challenge = ch
        self.ch_desc.configure(text=sim.CHALLENGES.get(ch, ""))
        self.eyes.set(meta.get("eyes", True))
        self.memory.set(meta.get("memory", True))
        self.method.set("Deep learning" if brain and brain.get("kind") == "ppo" else "Evolution")
        self.method_changed(reset=False)
        if brain and brain.get("kind") == "ppo":
            self.size_var.set(str(brain["hidden"]))
        elif brain:
            self.size_var.set(str(brain["n_hidden"]))
        self.body = body
        names = [b.name for b in sim.PRESETS]
        self.body_cb.configure(values=names + ([body.name] if body.name not in names else []))
        self.body_var.set(body.name)
        try:
            self.reset_model(brain_json=brain)
        except ValueError as e:
            messagebox.showwarning("Creature Lab", str(e))
            self.reset_model()
        self.status.configure(text=f"Loaded {body.name}: it keeps learning from where it left off.")

    # ------------------------------------------------------------------ coach
    def say(self, who, text):
        self.chat_box.configure(state="normal")
        if who == "you":
            self.chat_box.insert("end", "You  ", "you")
            self.chat_box.insert("end", text + "\n\n")
        elif who == "coach":
            self.chat_box.insert("end", "Coach  ", "coach")
            self.chat_box.insert("end", text + "\n\n")
        else:
            self.chat_box.insert("end", text + "\n\n", "note")
        self.chat_box.configure(state="disabled")
        self.chat_box.see("end")

    def context(self):
        m = self.trainer.model
        info = {
            "Creature": f"{self.body.name}: {len(self.body.nodes)} joints, {len(self.body.bones)} bones, {len(self.body.muscles)} muscles",
            "Body (JSON)": json.dumps(self.body.to_json()),
            "Challenge": f"{self.challenge}: {sim.CHALLENGES[self.challenge]}",
        }
        if m is not None:
            info["Training"] = m.summary()
            info["Generations / learning rounds so far"] = m.gen
            info["Best score so far"] = f"{m.best_ever:.2f}" if m.best_ever > -1e8 else "none yet"
            h = m.history[-12:]
            if h:
                info["Recent rounds (best, average)"] = "; ".join(f"{a:.2f}, {b:.2f}" for a, b, _ in h)
            if self.rep:
                info["Score of the creature on screen"] = f"{self.rep['fit']:.2f}"
        info["Training running"] = "yes" if self.trainer.running else "paused"
        return info

    def send(self, text=None):
        text = (text or self.ask_var.get()).strip()
        if not text:
            return
        self.ask_var.set("")
        self.say("you", text)
        self.chat.append({"role": "user", "content": text})
        key = self.cfg.get("api_key", "")
        model = self.cfg.get("model", coach.MODELS[0])
        ctx = self.context()
        history = self.chat[-12:]
        self.say("note", "Coach is thinking…")

        def work():
            try:
                reply = coach.ask(key, model, history, ctx)
                self.root.after(0, lambda: self.got_reply(reply))
            except coach.CoachError as e:
                self.root.after(0, lambda: self.got_error(str(e)))
            except Exception as e:
                self.root.after(0, lambda: self.got_error(f"Something went wrong: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _drop_thinking(self):
        self.chat_box.configure(state="normal")
        idx = self.chat_box.search("Coach is thinking…", "1.0", "end")
        if idx:
            self.chat_box.delete(idx, f"{idx} lineend +2c")
        self.chat_box.configure(state="disabled")

    def got_reply(self, reply):
        self._drop_thinking()
        self.chat.append({"role": "assistant", "content": reply})
        design, clean = coach.extract_design(reply)
        self.say("coach", clean)
        if design:
            try:
                b = sim.Body.from_json(design)
                probs = b.problems()
            except Exception as e:
                probs = [f"couldn't be read ({e})"]
            if probs:
                self.say("note", "The coach's design " + ", ".join(probs) + ". Ask it to fix that.")
                self.pending_design = None
                self.load_design_btn.configure(state="disabled")
            else:
                self.pending_design = b
                self.load_design_btn.configure(state="normal", text=f"⬇ Load “{b.name}”")

    def got_error(self, msg):
        self._drop_thinking()
        if self.chat and self.chat[-1]["role"] == "user":
            self.chat.pop()
        self.say("note", "⚠ " + msg)

    def load_design(self):
        if self.pending_design is None:
            return
        if self.editing:
            self.toggle_edit()
        self.set_body(self.pending_design)
        self.say("note", f"Loaded {self.pending_design.name}. Training started from scratch.")
        self.trainer.running = True
        self._sync_train_btn()

    def settings(self):
        top = tk.Toplevel(self.root)
        top.title("AI coach settings")
        top.configure(bg=PANEL)
        top.transient(self.root)
        f = ttk.Frame(top, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Claude API key", style="H.TLabel").pack(anchor="w")
        ttk.Label(f, text="Create one at console.anthropic.com → API keys. Each coach answer costs a fraction of a cent "
                          "to a few cents, billed to your API account. The key is saved only on this computer.",
                  style="Muted.TLabel", wraplength=420, justify="left").pack(anchor="w", pady=(2, 6))
        key = tk.StringVar(value=self.cfg.get("api_key", ""))
        ttk.Entry(f, textvariable=key, show="•", width=56).pack(anchor="w")
        ttk.Label(f, text="Model", style="H.TLabel").pack(anchor="w", pady=(12, 0))
        model = tk.StringVar(value=self.cfg.get("model", coach.MODELS[0]))
        ttk.Combobox(f, textvariable=model, values=coach.MODELS, width=30).pack(anchor="w", pady=(2, 0))
        ttk.Label(f, text="Haiku is fastest and cheapest; Sonnet and Opus think harder.", style="Muted.TLabel").pack(anchor="w")

        def ok():
            self.cfg["api_key"] = key.get().strip()
            self.cfg["model"] = model.get().strip() or coach.MODELS[0]
            try:
                coach.save_config(self.cfg)
            except OSError as e:
                messagebox.showerror("Creature Lab", f"Couldn't save settings: {e}")
            top.destroy()
            self.say("note", "Coach settings saved.")
        b = ttk.Frame(f)
        b.pack(anchor="e", pady=(14, 0))
        ttk.Button(b, text="Cancel", command=top.destroy).pack(side="right")
        ttk.Button(b, text="Save", style="Go.TButton", command=ok).pack(side="right", padx=6)

    def _prep_replay(self):
        frames = self.rep["frames"]
        P0 = np.stack([f[1][0] for f in frames])            # (T, N, 2) focus creature
        G = sim.ground(P0[:, :, 0], self.challenge)
        touch = P0[:, :, 1] <= G + 0.01
        self.contacts = [(P0[j, touch[j], 0], G[j, touch[j]]) for j in range(len(frames))]
        self.scale = view.auto_scale(self.rep["model"].body, WW, WH)
        self.cam = None

    # ------------------------------------------------------------------ main loop
    def loop(self):
        try:
            self.tick()
        except Exception:
            import traceback
            traceback.print_exc()
        self.root.after(33, self.loop)

    def tick(self):
        tr = self.trainer
        if tr.error:
            self.status.configure(text="Training error:\n" + tr.error.strip().splitlines()[-1])
            tr.error = None
        if self.editing:
            return
        tr.watch_each = self.watch_each.get()

        def newest():
            got = None
            while True:
                try:
                    x = tr.out.get_nowait()
                except queue.Empty:
                    break
                if x["model"] is tr.model:
                    got = x
            return got
        if self.rep is None:
            new = newest()
            if new:
                self.rep, self.idx, self.chart_cache = new, 0, None
                self._prep_replay()
                tr.want_replay = True        # start preparing the next one while this plays
            else:
                tr.want_replay = True
            if self.rep is None:
                self.world.show(view.draw_world(WW, WH, self.body, self.challenge, None, 0, title="Growing a brain…"))
                return
        n = len(self.rep["frames"])
        if self.idx >= n + 30:            # finished, plus a short pause on the last frame
            new = newest()
            if new:
                self.rep, self.chart_cache = new, None
                self._prep_replay()
            else:
                self.cam = None
            if tr.running:
                tr.want_replay = True        # prepare the next one while this plays
            self.idx = 0
        r = self.rep
        n = len(r["frames"])
        fi = min(int(self.idx), n - 1)
        fr = r["frames"][fi]
        now_t = time.perf_counter()
        dt = min(0.2, now_t - getattr(self, "_last_t", now_t))
        self._last_t = now_t
        self.idx += self.speed * dt * 30      # frames were recorded 30 times per simulated second
        m = r["model"]
        focus = fr[1][0]
        com = focus.mean(0)
        target_x = float(com[0])
        if self.challenge == "Hill climb":
            target_y = float(sim.ground(np.array([com[0]]), self.challenge)[0])
        elif self.challenge == "High jump":
            target_y = max(0.0, float(com[1]) - 1.0)
        else:
            target_y = 0.0
        if self.cam is None:
            self.cam = [target_x, target_y]
        k = min(1.0, dt * 6)
        self.cam[0] += (target_x - self.cam[0]) * k
        self.cam[1] += (target_y - self.cam[1]) * k
        cam = target_x
        if self.challenge == "High jump":
            now = float(focus[:, 1].mean()) - float(r["frames"][0][1][0][:, 1].mean())
        else:
            now = cam - float(r["frames"][0][1][0][:, 0].mean())
        unit = "generation" if m.method == "Evolution" else "learning round"
        trail = footprints = None
        if self.show_trails.get():
            frames = r["frames"]
            trail = [frames[j][1][0] for j in range(max(0, fi - 15), fi + 1)]
            footprints = []
            for j in range(max(0, fi - 90), fi + 1, 3):
                xs, gs = self.contacts[j]
                age = (fi - j) / 30.0
                footprints += [(x, g, age) for x, g in zip(xs, gs)]
        img = view.draw_world(WW, WH, m.body, self.challenge, fr, self.cam[0], cam_y=self.cam[1], scale=self.scale,
                              best_record=r["best"] if r["best"] > 0.3 else None,
                              gen=r["gen"], title=f"{m.body.name} · {self.challenge} · {m.method}",
                              dist_now=now, best_ever=r["best"] if r["best"] > -1e8 else None,
                              trail=trail, footprints=footprints, ghosts=3 if self.show_rivals.get() else 0, method=m.method)
        self.world.show(img)
        if now_t - getattr(self, "_brain_t", 0) > 0.08:
            self._brain_t = now_t
            labels = view.input_labels(m.body, m.s.eyes, len(m.body.muscles) if (m.method != "Evolution" and m.s.memory) else 0)
            self.brain_view.show(view.draw_brain(440, 330, labels, r["layers"], fr, note=m.method))
        if self.chart_cache is None:
            self.chart_cache = view.draw_chart(440, 190, r["history"], self.challenge)
            self.chart_view.show(self.chart_cache)
        word = "Generation" if m.method == "Evolution" else "Learning round"
        state = "training" if tr.running else "paused"
        self.status.configure(text=f"{word} {m.gen} · {state}\nOn screen: the best from {word.lower()} {r['gen']}.")


def main():
    root = tk.Tk()
    app = App(root)
    if "--shots" in sys.argv:
        out = sys.argv[sys.argv.index("--shots") + 1]
        os.makedirs(out, exist_ok=True)
        from PIL import ImageGrab

        def grab(name):
            try:
                root.update()
                x, y = root.winfo_rootx(), root.winfo_rooty()
                ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(os.path.join(out, name))
            except tk.TclError:
                pass

        def coach_demo():
            app.say("you", "Why does it move like that?")
            app.got_reply("It has learned to push off with its back legs while the front pair keeps it from tipping over.\n"
                          "```creature\n{\"name\": \"Strider\", \"color\": \"#ffb84d\", \"nodes\": [[0,0.02],[0.6,0.02],[0.3,0.5],[0.9,0.4]], "
                          "\"bones\": [[0,2],[1,2],[1,3]], \"muscles\": [[0,1],[2,3]]}\n```")

        def editor():
            app.toggle_edit()

        plan = [(lambda: None, 25000, "deep_learning.png"),
                (lambda: (app.method.set("Evolution"), app.method_changed()), 20000, "evolution.png"),
                (coach_demo, 1500, "coach.png"),
                (editor, 1500, "editor.png")]
        t = 1500
        for fn, wait, name in plan:
            root.after(t, fn)
            t += wait
            root.after(t, lambda n=name: grab(n))
            t += 300
        root.after(t + 300, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        log = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "creaturelab_error.log")
        with open(log, "w") as fh:
            traceback.print_exc(file=fh)
        raise
