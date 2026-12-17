"""AI coach for Creature Lab: talks to Claude through the Claude API (the person's own API key).

Uses only the Python standard library so the app stays small. The key is stored on this computer
in the user's app-data folder and is sent only to api.anthropic.com.
"""
import json
import os
import re
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]


def config_path():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    d = os.path.join(base, "CreatureLab")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "config.json")


def load_config():
    try:
        with open(config_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    with open(config_path(), "w") as f:
        json.dump(cfg, f)


SYSTEM = """You are the coach inside Creature Lab, a desktop app where people design 2D soft-body creatures and train their brains with AI.
Talk like a friendly, sharp coach: short paragraphs, plain words, concrete suggestions. Explain the AI ideas (neural networks, evolution, reinforcement learning, rewards, mutation, exploration) clearly when asked, without talking down.

How the simulation works (use these facts, don't invent others):
- A creature is joints (point masses) linked by bones (stiff springs) and muscles (springs whose target length the brain sets, up to ±38% of rest length, changing at most 2 rest-lengths per second). Gravity 9.81 m/s². Ground is very grippy: a joint touching the ground loses most of its sideways speed.
- Units are metres. Joint coordinates are (x, y) with y up and y = 0 the ground.
- Senses each moment (60 times a second): which joints touch the ground, every joint's position relative to the body's centre, the body's speed, its tilt, two clocks (1 Hz and 2 Hz), its height, optionally EYES (ground height 0.3, 0.6, 1.0, 1.5 and 2.2 m ahead), and optionally MEMORY.
- Challenges: Run (distance right in 12 s), High jump (best centre height gained), Hill climb (an 18% slope from 1.5 m), Hurdles (0.18 m tall, 0.25 m wide hurdles every 2.5 m from 2.5 m).
- Method "Evolution": a population of recurrent neural networks; the best ~40% breed (mixing weights) with random mutations; the top 10% survive unchanged. Memory = the hidden layer feeds back into itself.
- Method "Deep learning": PPO reinforcement learning with backpropagation and the Adam optimiser. Many copies play at once; the reward is progress each moment; exploration noise shrinks as it learns. Memory = it sees its own last move.

When the person asks for a new creature design (or when one would clearly help), include exactly one design as a fenced block labelled creature, like:
```creature
{"name": "Strider", "color": "#ffb84d", "nodes": [[0,0.02],[0.5,0.02],[0.25,0.5]], "bones": [[0,2],[1,2]], "muscles": [[0,1]]}
```
Rules for designs: 3 to 14 joints; x between 0 and 1.8, y between 0 and 1.4; at least one joint at y ≈ 0.02; joint indices start at 0; every joint must be linked by a bone or muscle; 2 to 12 muscles; no link from a joint to itself; avoid links shorter than 0.1 m. Bones make the frame rigid (triangles are stiff); muscles make it move. The app will offer a button to load it.
Keep answers under 220 words unless asked for more."""


def build_context(info):
    """info: dict the app fills in with the current state."""
    lines = ["Current state of the person's Creature Lab:"]
    for k, v in info.items():
        lines.append(f"- {k}: {v}")
    return "\n".join(lines)


class CoachError(Exception):
    pass


def ask(api_key, model, history, context, max_tokens=900, timeout=90):
    """history: [{"role": "user"/"assistant", "content": str}]. Returns the reply text."""
    if not api_key:
        raise CoachError("Add your Claude API key first (the ⚙ button).")
    msgs = [dict(m) for m in history]
    # put the live context in front of the latest question
    msgs[-1] = {"role": "user", "content": build_context(context) + "\n\nQuestion: " + msgs[-1]["content"]}
    body = json.dumps({"model": model, "max_tokens": max_tokens, "system": SYSTEM, "messages": msgs}).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "x-api-key": api_key, "anthropic-version": API_VERSION, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        if e.code == 401:
            raise CoachError("The API key wasn't accepted. Check it in the ⚙ settings.")
        if e.code == 404 or "model" in msg.lower():
            raise CoachError(f"That model isn't available on your account ({model}). Pick another in ⚙ settings. {msg}")
        if e.code == 429:
            raise CoachError("Rate limited by the API. Wait a few seconds and try again.")
        if e.code in (402, 400) and "credit" in msg.lower():
            raise CoachError("Your API account is out of credit. Add credit at console.anthropic.com.")
        raise CoachError(f"The API returned an error ({e.code}). {msg}")
    except urllib.error.URLError as e:
        raise CoachError(f"Couldn't reach the Claude API. Check your internet connection. ({e.reason})")
    except TimeoutError:
        raise CoachError("The coach took too long to answer. Try again.")
    parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
    text = "\n".join(p for p in parts if p).strip()
    if not text:
        raise CoachError("The coach sent back an empty answer. Try asking again.")
    return text


def extract_design(text):
    """Find a ```creature {...}``` block. Returns (dict or None, text without the block)."""
    m = re.search(r"```creature\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        m = re.search(r"```json\s*(\{[^`]*\"nodes\"[^`]*\})\s*```", text, re.S)
    if not m:
        return None, text
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return None, text
    clean = (text[: m.start()] + "\n[Design attached: use “Load this design”]\n" + text[m.end():]).strip()
    return d, clean
